"""Assignment 3: Spatial Overlays and Areal Interpolation.

Complete the three required ArcPy functions. Work on copies of input data,
use pathlib.Path for paths, and keep all intermediate outputs in the output
file geodatabase so they can be removed after each analysis.


"""

from pathlib import Path
import math
import arcpy


# ----------------------------------------------------------------------
# Shared validation and geoprocessing helpers
# ----------------------------------------------------------------------

_NUMERIC_FIELD_TYPES = {
    "SmallInteger", "Integer", "BigInteger", "Single", "Double"
}
_INTEGER_FIELD_TYPES = {"SmallInteger", "Integer", "BigInteger"}


def _exists(dataset):
    """Return True for either an ArcGIS dataset or a normal filesystem path."""
    return arcpy.Exists(str(dataset)) or Path(str(dataset)).exists()


def _require_exists(dataset, label):
    if not _exists(dataset):
        raise FileNotFoundError(f"{label} does not exist: {dataset}")


def _get_field(dataset, field_name):
    """Return a field object, matching field names without case sensitivity."""
    if not field_name:
        raise ValueError("A required field name was not supplied.")

    for field in arcpy.ListFields(str(dataset)):
        if field.name.lower() == str(field_name).lower():
            return field

    available = ", ".join(field.name for field in arcpy.ListFields(str(dataset)))
    raise ValueError(
        f"Field '{field_name}' was not found in {dataset}. "
        f"Available fields: {available}"
    )


def _has_field(dataset, field_name):
    return any(
        field.name.lower() == str(field_name).lower()
        for field in arcpy.ListFields(str(dataset))
    )


def _require_numeric_field(dataset, field_name):
    field = _get_field(dataset, field_name)
    if field.type not in _NUMERIC_FIELD_TYPES:
        raise TypeError(
            f"Field '{field.name}' must be numeric; its type is {field.type}."
        )
    return field


def _spatial_reference(dataset):
    """Get and validate a dataset's spatial reference."""
    spatial_ref = arcpy.Describe(str(dataset)).spatialReference
    if (
        spatial_ref is None
        or spatial_ref.type == "Unknown"
        or not spatial_ref.name
        or spatial_ref.name.lower() == "unknown"
    ):
        raise ValueError(f"{dataset} has an unknown coordinate system.")
    return spatial_ref


def _require_projected_meters(spatial_ref, label):
    """Require a projected coordinate system whose linear unit is meters."""
    unit_name = (spatial_ref.linearUnitName or "").lower()
    if spatial_ref.type != "Projected" or "meter" not in unit_name:
        raise ValueError(
            f"{label} must use a projected coordinate system in meters; "
            f"found '{spatial_ref.name}' ({spatial_ref.type}, "
            f"{spatial_ref.linearUnitName})."
        )


def _same_spatial_reference(first, second):
    """Compare coordinate systems by WKID when possible, otherwise by WKT."""
    first_code = getattr(first, "factoryCode", 0)
    second_code = getattr(second, "factoryCode", 0)
    if first_code and second_code:
        return first_code == second_code
    return first.exportToString() == second.exportToString()


def _require_matching_projected_meters(first_dataset, second_dataset):
    first_sr = _spatial_reference(first_dataset)
    second_sr = _spatial_reference(second_dataset)
    _require_projected_meters(first_sr, first_dataset)
    _require_projected_meters(second_sr, second_dataset)
    if not _same_spatial_reference(first_sr, second_sr):
        raise ValueError(
            "The input datasets must use the same projected coordinate system. "
            f"Found '{first_sr.name}' and '{second_sr.name}'."
        )
    return first_sr


def _require_geometry(dataset, expected_type, label):
    actual_type = arcpy.Describe(str(dataset)).shapeType
    if actual_type.lower() != expected_type.lower():
        raise TypeError(
            f"{label} must contain {expected_type} geometry; "
            f"found {actual_type} geometry."
        )


def _check_geometry(dataset, workspace):
    """Check geometry without modifying the user's input feature class."""
    check_table = arcpy.CreateUniqueName("hw3_geometry_check", str(workspace))
    try:
        arcpy.management.CheckGeometry(str(dataset), check_table)
        problem_count = int(arcpy.management.GetCount(check_table)[0])
        if problem_count:
            raise ValueError(
                f"{dataset} contains {problem_count} geometry problem(s). "
                "Correct the input geometry and run the function again."
            )
    finally:
        if arcpy.Exists(check_table):
            arcpy.management.Delete(check_table)


def _read_unique_values(dataset, field_name, label):
    """Read non-null, unique key values and return them as a set."""
    values = set()
    with arcpy.da.SearchCursor(str(dataset), [field_name]) as rows:
        for (value,) in rows:
            if value is None or (isinstance(value, str) and not value.strip()):
                raise ValueError(f"{label} contains a null or blank '{field_name}' value.")
            if value in values:
                raise ValueError(f"{label} contains duplicate '{field_name}' values.")
            values.add(value)
    return values


def _validate_nonnegative_values(dataset, field_name):
    """Check that a population-count field contains finite, nonnegative values."""
    with arcpy.da.SearchCursor(str(dataset), [field_name]) as rows:
        for row_number, (value,) in enumerate(rows, start=1):
            if value is None:
                raise ValueError(
                    f"Population field '{field_name}' contains a null value "
                    f"at record {row_number}."
                )
            try:
                number = float(value)
            except (TypeError, ValueError) as exc:
                raise ValueError(
                    f"Population field '{field_name}' contains a nonnumeric value "
                    f"at record {row_number}."
                ) from exc
            if not math.isfinite(number) or number < 0:
                raise ValueError(
                    f"Population field '{field_name}' must contain finite, "
                    f"nonnegative counts; invalid value at record {row_number}."
                )


def _validate_output_in_gdb(output_fc):
    """Check that output_fc names a new feature class in an existing .gdb."""
    output_path = Path(str(output_fc))
    workspace = output_path.parent

    if not arcpy.Exists(str(workspace)):
        raise FileNotFoundError(
            f"The output geodatabase does not exist: {workspace}"
        )
    if workspace.suffix.lower() != ".gdb":
        raise ValueError(
            f"Output must be directly inside an existing file geodatabase: {workspace}"
        )

    workspace_description = arcpy.Describe(str(workspace))
    if getattr(workspace_description, "workspaceType", None) != "LocalDatabase":
        raise ValueError(f"Output workspace is not a file geodatabase: {workspace}")

    valid_name = arcpy.ValidateTableName(output_path.name, str(workspace))
    if valid_name != output_path.name:
        raise ValueError(
            f"'{output_path.name}' is not a valid geodatabase feature-class name. "
            f"Use '{valid_name}' instead."
        )
    if arcpy.Exists(str(output_path)):
        raise FileExistsError(f"Output already exists; choose a new name: {output_path}")

    return output_path, workspace


def _unique_field_name(base_name, dataset, workspace):
    """Make a valid field name that does not already exist in dataset."""
    candidate = arcpy.ValidateFieldName(base_name, str(workspace))
    existing = {field.name.lower() for field in arcpy.ListFields(str(dataset))}
    if candidate.lower() not in existing:
        return candidate

    suffix_number = 1
    while True:
        candidate = arcpy.ValidateFieldName(
            f"{base_name}_{suffix_number}", str(workspace)
        )
        if candidate.lower() not in existing:
            return candidate
        suffix_number += 1


def _field_type_for_copy(field):
    """Map an ArcPy field type to the AddField type needed for a key copy."""
    type_map = {
        "SmallInteger": "SHORT",
        "Integer": "LONG",
        "BigInteger": "BIGINTEGER",
        "String": "TEXT",
    }
    if field.type not in type_map:
        raise TypeError(
            f"Polygon ID field '{field.name}' must be text or an integer; "
            f"found {field.type}."
        )
    return type_map[field.type]


def _report_error(problem_name, error):
    """Print a useful message and any ArcPy geoprocessing error details."""
    print(f"{problem_name} failed: {error}")
    try:
        messages = arcpy.GetMessages(2)
        if messages:
            print(messages)
    except Exception:
        pass


def _delete_if_exists(dataset):
    if dataset and arcpy.Exists(str(dataset)):
        arcpy.management.Delete(str(dataset))


# ----------------------------------------------------------------------
# Student identification
# ----------------------------------------------------------------------

    def hawkid():
        return ["Aiden Perryman", "arperryman"]

# ----------------------------------------------------------------------
# Problem 1 (20 points)
# ----------------------------------------------------------------------
def prepare_data(input_fc, output_geodatabase, out_coordinate_system,
                 join_table=None, join_field=None, value_field=None):
    """Create/reuse a file geodatabase, project one input, and optionally join a CSV.

    The projected feature class keeps the input's base name and attributes.
    When join_table is supplied, only join_field and value_field are imported
    from that table before value_field is joined onto the projected polygons.
    The input feature class and join table are never modified.
    """
    created_feature_class = None
    imported_join_table = None

    try:
        _require_exists(input_fc, "Input feature class")
        input_description = arcpy.Describe(str(input_fc))
        input_shape_type = input_description.shapeType
        if input_shape_type not in {"Point", "Multipoint", "Polyline", "Polygon"}:
            raise TypeError(
                f"Unsupported input geometry type: {input_shape_type}. "
                "Use a point, multipoint, polyline, or polygon feature class."
            )

        input_sr = _spatial_reference(input_fc)

        # Accept a SpatialReference object, WKID, coordinate-system name, or .prj path.
        if hasattr(out_coordinate_system, "type") and hasattr(
            out_coordinate_system, "linearUnitName"
        ):
            output_sr = out_coordinate_system
        elif isinstance(out_coordinate_system, (int, float)):
            output_sr = arcpy.SpatialReference(int(out_coordinate_system))
        else:
            coordinate_system_value = str(out_coordinate_system)
            if coordinate_system_value.isdigit():
                output_sr = arcpy.SpatialReference(int(coordinate_system_value))
            else:
                output_sr = arcpy.SpatialReference(coordinate_system_value)

        _require_projected_meters(output_sr, "Output coordinate system")

        # Create the geodatabase only when it does not already exist.
        gdb_path = Path(str(output_geodatabase))
        if gdb_path.suffix.lower() != ".gdb":
            raise ValueError(
                "output_geodatabase must be a file-geodatabase path ending in .gdb."
            )
        if not arcpy.Exists(str(gdb_path)):
            if not gdb_path.parent.exists():
                raise FileNotFoundError(
                    f"The parent folder for the output geodatabase does not exist: "
                    f"{gdb_path.parent}"
                )
            arcpy.management.CreateFileGDB(str(gdb_path.parent), gdb_path.name)
        if getattr(arcpy.Describe(str(gdb_path)), "workspaceType", None) != "LocalDatabase":
            raise ValueError(f"The requested output is not a file geodatabase: {gdb_path}")

        # Check inputs before doing any geoprocessing.
        _check_geometry(input_fc, gdb_path)

        supplied_join_arguments = [
            join_table is not None,
            join_field is not None,
            value_field is not None,
        ]
        if any(supplied_join_arguments) and not all(supplied_join_arguments):
            raise ValueError(
                "Supply join_table, join_field, and value_field together, or omit all three."
            )

        if join_table is not None:
            _require_exists(join_table, "Join table")
            if input_shape_type != "Polygon":
                raise TypeError("The optional census/ACS attribute join requires polygon input.")

            target_join_field = _get_field(input_fc, join_field)
            if target_join_field.type == "OID":
                raise TypeError("Use a census ID field, not the polygon ObjectID, as join_field.")
            _read_unique_values(input_fc, target_join_field.name, "Input polygons")
            _require_numeric_field(join_table, value_field)
            table_join_field = _get_field(join_table, join_field)
            if target_join_field.type != table_join_field.type:
                raise TypeError(
                    f"Join-key field types must match. Input polygons use "
                    f"{target_join_field.type}; join table uses {table_join_field.type}."
                )
            if _has_field(input_fc, value_field):
                raise ValueError(
                    f"The input polygons already contain a '{value_field}' field. "
                    "Choose a different value_field or use a clean input."
                )

        input_base_name = Path(str(input_fc)).stem
        output_name = arcpy.ValidateTableName(input_base_name, str(gdb_path))
        if not output_name:
            raise ValueError(f"Could not create a valid output name from {input_base_name}.")

        output_fc = gdb_path / output_name
        if arcpy.Exists(str(output_fc)):
            raise FileExistsError(
                f"The prepared feature class already exists: {output_fc}. "
                "Choose a new geodatabase or remove/rename the previous output."
            )

        created_feature_class = output_fc
        arcpy.management.Project(str(input_fc), str(output_fc), output_sr)

        if join_table is not None:
            # Import only the ID and numeric value fields from the supplied table.
            table_name = arcpy.ValidateTableName(f"{output_name}_join", str(gdb_path))
            join_table_candidate = gdb_path / table_name
            if arcpy.Exists(str(join_table_candidate)):
                raise FileExistsError(
                    f"The imported join-table name is already in use: {join_table_candidate}"
                )
            imported_join_table = join_table_candidate

            field_mappings = arcpy.FieldMappings()
            for field_name in (join_field, value_field):
                field_map = arcpy.FieldMap()
                field_map.addInputField(str(join_table), field_name)
                field_mappings.addFieldMap(field_map)

            arcpy.conversion.TableToTable(
                str(join_table), str(gdb_path), table_name, "", field_mappings
            )

            imported_key = _get_field(imported_join_table, join_field)
            imported_value = _require_numeric_field(imported_join_table, value_field)
            if imported_key.type != target_join_field.type:
                raise TypeError(
                    f"Imported join-key type ({imported_key.type}) does not match "
                    f"polygon join-key type ({target_join_field.type})."
                )

            # Require a unique table key and ensure every polygon ID has a match.
            polygon_keys = _read_unique_values(
                output_fc, target_join_field.name, "Projected polygons"
            )
            table_keys = _read_unique_values(
                imported_join_table, imported_key.name, "Imported join table"
            )
            missing_keys = polygon_keys - table_keys
            if missing_keys:
                raise ValueError(
                    f"The join table is missing {len(missing_keys)} polygon ID value(s)."
                )

            arcpy.management.JoinField(
                str(output_fc),
                target_join_field.name,
                str(imported_join_table),
                imported_key.name,
                [imported_value.name],
            )

        return str(output_fc)

    except Exception as error:
        _report_error("prepare_data", error)
        _delete_if_exists(created_feature_class)
        _delete_if_exists(imported_join_table)
        raise


# ----------------------------------------------------------------------
# Problem 2 (40 points)
# ----------------------------------------------------------------------
def estimatePopulationInZone(source_polygons, population_field, study_zone,
                             output_fc):
    """Estimate population inside a study zone using area-weighted interpolation.

    The study-zone polygons are dissolved first so overlapping zone features
    are counted once. The source polygons are copied, their complete areas are
    recorded in SRC_KM2, and the intersected pieces receive PART_KM2 and EST_POP.
    The return value is the unrounded sum of EST_POP.
    """
    temporary_datasets = []
    output_created = False

    try:
        _require_exists(source_polygons, "Source census polygons")
        _require_exists(study_zone, "Study zone")
        _require_geometry(source_polygons, "Polygon", "Source census polygons")
        _require_geometry(study_zone, "Polygon", "Study zone")

        output_path, workspace = _validate_output_in_gdb(output_fc)
        _require_matching_projected_meters(source_polygons, study_zone)
        _check_geometry(source_polygons, workspace)
        _check_geometry(study_zone, workspace)

        population = _require_numeric_field(source_polygons, population_field)
        _validate_nonnegative_values(source_polygons, population.name)

        reserved_fields = {"SRC_KM2", "PART_KM2", "EST_POP"}
        existing_source_fields = {
            field.name.upper() for field in arcpy.ListFields(str(source_polygons))
        }
        conflicts = reserved_fields.intersection(existing_source_fields)
        if conflicts:
            raise ValueError(
                "Source polygons already contain reserved output field(s): "
                + ", ".join(sorted(conflicts))
            )

        source_copy = arcpy.CreateUniqueName("hw3_source_copy", str(workspace))
        dissolved_zone = arcpy.CreateUniqueName("hw3_zone_dissolved", str(workspace))
        area_summary = arcpy.CreateUniqueName("hw3_population_summary", str(workspace))
        temporary_datasets.extend([source_copy, dissolved_zone, area_summary])

        # Preserve the source dataset and add each source polygon's FULL area.
        arcpy.management.CopyFeatures(str(source_polygons), source_copy)
        arcpy.management.AddField(source_copy, "SRC_KM2", "DOUBLE")
        arcpy.management.CalculateField(
            source_copy,
            "SRC_KM2",
            "!shape.area@SQUAREKILOMETERS!",
            "PYTHON3",
        )

        with arcpy.da.SearchCursor(source_copy, ["SRC_KM2"]) as rows:
            for row_number, (area_km2,) in enumerate(rows, start=1):
                if area_km2 is None or area_km2 <= 0:
                    raise ValueError(
                        f"Source polygon {row_number} has zero or invalid area."
                    )

        # Dissolve overlapping study-zone features to make a geometric union.
        arcpy.management.Dissolve(
            str(study_zone), dissolved_zone, multi_part="MULTI_PART"
        )

        # Polygon-on-polygon Intersect creates the actual overlap pieces.
        output_created = True
        arcpy.analysis.Intersect(
            [source_copy, dissolved_zone], str(output_path), "ALL", None, "INPUT"
        )

        # SRC_KM2 came from the uncut source copy; PART_KM2 is each piece's area.
        arcpy.management.AddField(str(output_path), "PART_KM2", "DOUBLE")
        arcpy.management.CalculateField(
            str(output_path),
            "PART_KM2",
            "!shape.area@SQUAREKILOMETERS!",
            "PYTHON3",
        )
        arcpy.management.AddField(str(output_path), "EST_POP", "DOUBLE")

        output_population_field = _get_field(output_path, population.name).name
        source_area_field = _get_field(output_path, "SRC_KM2").name
        part_area_field = _get_field(output_path, "PART_KM2").name
        estimate_field = _get_field(output_path, "EST_POP").name

        estimate_expression = (
            f"0.0 if !{source_area_field}! <= 0 else "
            f"(!{output_population_field}! * !{part_area_field}! / !{source_area_field}!)"
        )
        arcpy.management.CalculateField(
            str(output_path), estimate_field, estimate_expression, "PYTHON3"
        )

        # Summary Statistics returns the unrounded total; an empty overlay is zero.
        arcpy.analysis.Statistics(
            str(output_path), area_summary, [[estimate_field, "SUM"]]
        )
        total_field = _get_field(area_summary, f"SUM_{estimate_field}").name
        total_population = 0.0
        with arcpy.da.SearchCursor(area_summary, [total_field]) as rows:
            for (value,) in rows:
                if value is not None:
                    total_population = float(value)
                break

        return total_population

    except Exception as error:
        _report_error("estimatePopulationInZone", error)
        if output_created:
            _delete_if_exists(output_fc)
        raise

    finally:
        for temporary_dataset in temporary_datasets:
            _delete_if_exists(temporary_dataset)


# ----------------------------------------------------------------------
# Problem 3 (40 points)
# ----------------------------------------------------------------------
def summarizeLineLength(lines, polygons, polygon_id_field, output_fc):
    """Sum intersecting line length per polygon and preserve every polygon.

    Intersect is explicitly set to LINE so point-only touches are not counted.
    Each intersected line record contributes its length, and the summary is
    joined back to a copy of all polygons. Polygons without lines receive zero.
    """
    temporary_datasets = []
    output_created = False

    try:
        _require_exists(lines, "Input lines")
        _require_exists(polygons, "Input polygons")
        _require_geometry(lines, "Polyline", "Input lines")
        _require_geometry(polygons, "Polygon", "Input polygons")

        output_path, workspace = _validate_output_in_gdb(output_fc)
        _require_matching_projected_meters(lines, polygons)
        _check_geometry(lines, workspace)
        _check_geometry(polygons, workspace)

        polygon_id = _get_field(polygons, polygon_id_field)
        if polygon_id.type not in (_INTEGER_FIELD_TYPES | {"String"}):
            raise TypeError(
                "polygon_id_field must be a unique text or integer field; "
                f"'{polygon_id.name}' has type {polygon_id.type}."
            )
        _read_unique_values(polygons, polygon_id.name, "Input polygons")

        if _has_field(polygons, "LINE_KM"):
            raise ValueError(
                "Input polygons already contain LINE_KM. Use a clean input or "
                "rename that field before running the function."
            )

        work_polygons = arcpy.CreateUniqueName("hw3_polygons_with_key", str(workspace))
        intersect_lines = arcpy.CreateUniqueName("hw3_line_polygon_intersect", str(workspace))
        line_summary = arcpy.CreateUniqueName("hw3_line_length_summary", str(workspace))
        temporary_datasets.extend([work_polygons, intersect_lines, line_summary])

        # Add a collision-proof copy of the polygon ID for the overlay summary.
        arcpy.management.CopyFeatures(str(polygons), work_polygons)
        # The temporary key must be absent from BOTH inputs so Intersect does
        # not rename either copy of a same-named field.
        used_field_names = {
            field.name.lower()
            for dataset in (work_polygons, lines)
            for field in arcpy.ListFields(str(dataset))
        }
        temp_id_field = arcpy.ValidateFieldName("HW3_PID", str(workspace))
        suffix_number = 1
        while temp_id_field.lower() in used_field_names:
            temp_id_field = arcpy.ValidateFieldName(
                f"HW3_PID_{suffix_number}", str(workspace)
            )
            suffix_number += 1

        add_field_type = _field_type_for_copy(polygon_id)
        add_field_kwargs = {}
        if polygon_id.type == "String":
            add_field_kwargs["field_length"] = polygon_id.length
        arcpy.management.AddField(
            work_polygons, temp_id_field, add_field_type, **add_field_kwargs
        )
        arcpy.management.CalculateField(
            work_polygons,
            temp_id_field,
            f"!{polygon_id.name}!",
            "PYTHON3",
        )

        # LINE output counts shared-boundary linework for each polygon and drops point touches.
        arcpy.analysis.Intersect(
            [str(lines), work_polygons],
            intersect_lines,
            "ALL",
            None,
            "LINE",
        )
        # Use a new measurement field even when the road data already has a
        # field named LINE_KM or another similarly named attribute.
        intersect_length_field = _unique_field_name(
            "HW3_LEN_KM", intersect_lines, workspace
        )
        arcpy.management.AddField(intersect_lines, intersect_length_field, "DOUBLE")
        arcpy.management.CalculateField(
            intersect_lines,
            intersect_length_field,
            "!shape.length@KILOMETERS!",
            "PYTHON3",
        )

        intersect_id_field = _get_field(intersect_lines, temp_id_field).name
        intersect_length_field = _get_field(intersect_lines, intersect_length_field).name
        arcpy.analysis.Statistics(
            intersect_lines,
            line_summary,
            [[intersect_length_field, "SUM"]],
            intersect_id_field,
        )

        # Copy all polygons first, then add a zero-valued result field.
        output_created = True
        arcpy.management.CopyFeatures(str(polygons), str(output_path))
        arcpy.management.AddField(str(output_path), "LINE_KM", "DOUBLE")
        arcpy.management.CalculateField(
            str(output_path), "LINE_KM", "0.0", "PYTHON3"
        )

        summary_count = int(arcpy.management.GetCount(line_summary)[0])
        if summary_count > 0:
            summary_length_field = _get_field(
                line_summary, f"SUM_{intersect_length_field}"
            ).name

            # Avoid a name collision if the original polygons already use this field.
            if _has_field(output_path, summary_length_field):
                new_summary_name = _unique_field_name(
                    "HW3_SUM_KM", output_path, workspace
                )
                arcpy.management.AlterField(
                    line_summary,
                    summary_length_field,
                    new_field_name=new_summary_name,
                )
                summary_length_field = new_summary_name

            arcpy.management.JoinField(
                str(output_path),
                polygon_id.name,
                line_summary,
                intersect_id_field,
                [summary_length_field],
            )
            joined_length_field = _get_field(output_path, summary_length_field).name
            arcpy.management.CalculateField(
                str(output_path),
                "LINE_KM",
                f"0.0 if !{joined_length_field}! is None else !{joined_length_field}!",
                "PYTHON3",
            )
            arcpy.management.DeleteField(str(output_path), [joined_length_field])

        return str(output_path)

    except Exception as error:
        _report_error("summarizeLineLength", error)
        if output_created:
            _delete_if_exists(output_fc)
        raise

    finally:
        for temporary_dataset in temporary_datasets:
            _delete_if_exists(temporary_dataset)


######################################################################
# MAKE NO CHANGES BEYOND THIS POINT.
######################################################################
if __name__ == "__main__" and hawkid()[1] == "hawkid":
    print("### Error: YOU MUST provide your HawkID in the hawkid() function.")
