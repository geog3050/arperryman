import arcpy
import os


def hawkid():
    return ["Aiden Perryman", "arperryman"]

######################################################################
# Problem 1: Print feature class names and geometry types
######################################################################
def printFeatureClassNames(workspace):
    old_workspace = arcpy.env.workspace

    try:
        # Check whether the workspace exists.
        if not arcpy.Exists(workspace):
            raise ValueError(f"Workspace does not exist: {workspace}")

        # Set the workspace so ArcPy can list its contents.
        arcpy.env.workspace = workspace

        feature_class_paths = []

        # Get feature classes directly inside the workspace.
        for fc in arcpy.ListFeatureClasses() or []:
            feature_class_paths.append(os.path.join(workspace, fc))

        # Also get feature classes inside feature datasets.
        for dataset in arcpy.ListDatasets("", "Feature") or []:
            for fc in arcpy.ListFeatureClasses(
                feature_dataset=dataset
            ) or []:
                feature_class_paths.append(
                    os.path.join(workspace, dataset, fc)
                )

        if not feature_class_paths:
            print("No feature classes found in the workspace.")
            return

        # Describe each feature class to determine its geometry type.
        for fc_path in feature_class_paths:
            description = arcpy.Describe(fc_path)
            geometry_type = description.shapeType.lower()

            # ArcPy calls line geometry "Polyline".
            if geometry_type == "polyline":
                geometry_type = "line"

            print(
                f"{description.baseName} is a "
                f"{geometry_type} feature class"
            )

    except arcpy.ExecuteError:
        print(f"ArcPy error: {arcpy.GetMessages(2)}")

    except Exception as error:
        print(f"Error in printFeatureClassNames: {error}")

    finally:
        # Restore the original workspace setting.
        arcpy.env.workspace = old_workspace


######################################################################
# Problem 2: Print numerical field names and types
######################################################################
def printNumericalFieldNames(inputFc, workspace):
    old_workspace = arcpy.env.workspace

    try:
        # Check that the workspace exists.
        if not arcpy.Exists(workspace):
            raise ValueError(f"Workspace does not exist: {workspace}")

        arcpy.env.workspace = workspace

        # Use the supplied path, or look for the dataset in the workspace.
        if arcpy.Exists(inputFc):
            fc_path = inputFc
        else:
            fc_path = os.path.join(workspace, inputFc)

        if not arcpy.Exists(fc_path):
            raise ValueError(f"Feature class not found: {inputFc}")

        # ArcPy field types considered numerical.
        numerical_types = {
            "SmallInteger": "small integer",
            "Integer": "integer",
            "BigInteger": "big integer",
            "Single": "float",
            "Double": "double"
        }

        # Examine the fields and print only numerical ones.
        for field in arcpy.ListFields(fc_path):
            if field.type in numerical_types:
                print(
                    f"{field.name}: "
                    f"{numerical_types[field.type]}"
                )

    except arcpy.ExecuteError:
        print(f"ArcPy error: {arcpy.GetMessages(2)}")

    except Exception as error:
        print(f"Error in printNumericalFieldNames: {error}")

    finally:
        # Restore the original workspace setting.
        arcpy.env.workspace = old_workspace


######################################################################
# Problem 3: Export feature classes by shape type
######################################################################
def exportFeatureClassesByShapeType(
    input_geodatabase, shapeType, output_geodatabase
):
    try:
        # Check that the input geodatabase exists.
        if not arcpy.Exists(input_geodatabase):
            raise ValueError(
                f"Input geodatabase does not exist: "
                f"{input_geodatabase}"
            )

        # Convert the requested shape type into ArcPy terminology.
        shape_aliases = {
            "point": "point",
            "line": "polyline",
            "polyline": "polyline",
            "polygon": "polygon"
        }

        requested_shape = str(shapeType).strip().lower()

        if requested_shape not in shape_aliases:
            raise ValueError(
                "Shape type must be point, line, or polygon."
            )

        target_shape = shape_aliases[requested_shape]

        # Make the output path absolute and ensure it ends in .gdb.
        output_gdb = os.path.abspath(output_geodatabase)

        if not output_gdb.lower().endswith(".gdb"):
            output_gdb += ".gdb"

        # CreateFileGDB requires an existing parent folder.
        parent_folder = os.path.dirname(output_gdb)
        gdb_name = os.path.basename(output_gdb)

        if not os.path.isdir(parent_folder):
            raise ValueError(
                f"Output parent folder does not exist: {parent_folder}"
            )

        # Do not overwrite an existing geodatabase.
        if arcpy.Exists(output_gdb):
            raise ValueError(
                f"Output geodatabase already exists: {output_gdb}"
            )

        # Create the output geodatabase.
        arcpy.management.CreateFileGDB(
            parent_folder, gdb_name
        )

        print(f"Created output geodatabase: {output_gdb}")

        copied_count = 0

        # Walk finds feature classes, including those inside datasets.
        for dirpath, dirnames, filenames in arcpy.da.Walk(
            input_geodatabase, datatype="FeatureClass"
        ):
            for fc in filenames:
                input_fc = os.path.join(dirpath, fc)

                # Determine the geometry type of the current feature class.
                description = arcpy.Describe(input_fc)
                current_shape = description.shapeType.lower()

                # Skip feature classes with the wrong geometry type.
                if current_shape != target_shape:
                    continue

                # Preserve the original name when possible.
                output_name = arcpy.ValidateTableName(
                    os.path.splitext(fc)[0], output_gdb
                )

                output_fc = os.path.join(output_gdb, output_name)

                # Avoid a name collision if multiple datasets contain
                # feature classes with the same name.
                suffix = 1
                while arcpy.Exists(output_fc):
                    output_name = arcpy.ValidateTableName(
                        f"{os.path.splitext(fc)[0]}_{suffix}",
                        output_gdb
                    )
                    output_fc = os.path.join(
                        output_gdb, output_name
                    )
                    suffix += 1

                # Copy the matching feature class into the new GDB.
                arcpy.management.CopyFeatures(input_fc, output_fc)

                print(f"Copied: {fc}")
                copied_count += 1

        print(
            f"Finished. Copied {copied_count} feature class(es) "
            f"with shape type '{requested_shape}'."
        )

    except arcpy.ExecuteError:
        print(
            "ArcPy error in exportFeatureClassesByShapeType: "
            f"{arcpy.GetMessages(2)}"
        )

    except Exception as error:
        print(
            f"Error in exportFeatureClassesByShapeType: {error}"
        )


######################################################################
# Problem 4: Join a table to a feature class and export
######################################################################
def exportAttributeJoin(
    inputFc, idFieldInputFc, inputTable, idFieldTable, workspace
):
    input_layer = None
    table_view = None

    try:
        # Check that the output workspace exists.
        if not arcpy.Exists(workspace):
            raise ValueError(
                f"Output workspace does not exist: {workspace}"
            )

        # Find an input dataset by its supplied path or by its name
        # relative to the workspace.
        def resolve_dataset(dataset):
            if arcpy.Exists(dataset):
                return dataset

            candidate = os.path.join(workspace, dataset)

            if arcpy.Exists(candidate):
                return candidate

            raise ValueError(f"Dataset not found: {dataset}")

        input_fc_path = resolve_dataset(inputFc)
        input_table_path = resolve_dataset(inputTable)

        # Confirm that the requested join fields exist.
        fc_fields = {
            field.name.lower(): field.name
            for field in arcpy.ListFields(input_fc_path)
        }

        table_fields = {
            field.name.lower(): field.name
            for field in arcpy.ListFields(input_table_path)
        }

        if idFieldInputFc.lower() not in fc_fields:
            raise ValueError(
                f"Join field '{idFieldInputFc}' was not found "
                f"in {input_fc_path}"
            )

        if idFieldTable.lower() not in table_fields:
            raise ValueError(
                f"Join field '{idFieldTable}' was not found "
                f"in {input_table_path}"
            )

        # Use the actual field names from the datasets.
        fc_join_field = fc_fields[idFieldInputFc.lower()]
        table_join_field = table_fields[idFieldTable.lower()]

        # Build an output name from the input feature class name.
        base_name = os.path.splitext(
            os.path.basename(input_fc_path)
        )[0]

        # A file geodatabase stores feature classes without .shp.
        is_geodatabase = (
            os.path.normpath(workspace).lower().endswith(".gdb")
        )

        if is_geodatabase:
            output_name = arcpy.ValidateTableName(
                f"{base_name}_joined", workspace
            )
            output_fc = os.path.join(workspace, output_name)

        elif os.path.isdir(workspace):
            # A folder workspace stores the output as a shapefile.
            output_name = arcpy.ValidateTableName(
                f"{base_name}_joined", workspace
            )
            output_fc = os.path.join(
                workspace, output_name + ".shp"
            )

        else:
            raise ValueError(
                "The output workspace must be a folder "
                "or a file geodatabase."
            )

        # Do not overwrite an existing output feature class.
        if arcpy.Exists(output_fc):
            raise ValueError(
                f"Output already exists: {output_fc}"
            )

        # Count the records that should match based on their join keys.
        # Strings are compared without regard to capitalization,
        # consistent with ArcPy's one-to-first join behavior.
        table_keys = set()

        with arcpy.da.SearchCursor(
            input_table_path, [table_join_field]
        ) as cursor:
            for (value,) in cursor:
                if value is not None:
                    if isinstance(value, str):
                        value = value.casefold()

                    table_keys.add(value)

        matched_count = 0
        unmatched_count = 0

        with arcpy.da.SearchCursor(
            input_fc_path, [fc_join_field]
        ) as cursor:
            for (value,) in cursor:
                if isinstance(value, str):
                    value = value.casefold()

                # Null join values are treated as unmatched.
                if value is not None and value in table_keys:
                    matched_count += 1
                else:
                    unmatched_count += 1

        # Create temporary feature-layer and table-view names.
        # Unique names help prevent conflicts when rerunning the script.
        input_layer = "hw2_input_" + uuid.uuid4().hex
        table_view = "hw2_table_" + uuid.uuid4().hex

        # Create the temporary layer and table view.
        arcpy.management.MakeFeatureLayer(
            input_fc_path, input_layer
        )

        arcpy.management.MakeTableView(
            input_table_path, table_view
        )

        # Keep all input features and use a one-to-first join.
        arcpy.management.AddJoin(
            input_layer,
            fc_join_field,
            table_view,
            table_join_field,
            "KEEP_ALL",
            "NO_INDEX_JOIN_FIELDS",
            "NO_REBUILD_INDEX",
            "JOIN_ONE_TO_FIRST"
        )

        # Export the joined layer to a permanent feature class.
        arcpy.management.CopyFeatures(input_layer, output_fc)

        # Report the output path and join statistics.
        print(f"Joined feature class saved to: {output_fc}")
        print(f"Matched records: {matched_count}")
        print(f"Unmatched records: {unmatched_count}")

    except arcpy.ExecuteError:
        print(
            "ArcPy error in exportAttributeJoin: "
            f"{arcpy.GetMessages(2)}"
        )

    except Exception as error:
        print(f"Error in exportAttributeJoin: {error}")

    finally:
        # Delete temporary layers and views when finished.
        for temporary_item in (input_layer, table_view):
            if temporary_item:
                try:
                    if arcpy.Exists(temporary_item):
                        arcpy.management.Delete(temporary_item)
                except Exception:
                    pass


######################################################################
# MAKE NO CHANGES BEYOND THIS POINT.
######################################################################