# SEES 3050 Geospatial Programming Portfolio

**Aiden Perryman**  
University of Iowa, Fall 2026  
aidenperryman24@gmail.com 

## About me

I am currently an Environmental Policy student at the University of Iowa. I am also working towards achieving a certificate in Geographic Information Science. I am keen to understand why environmental characteristics differ between communities and how this influences decisions relating to both land and policy.

Using GIS I have analyzed changes in corn and soybean land use within northwest Iowa. I also looked at whether more poorly off counties in Iowa experience greater levels of air pollution. Like many people, I enjoy analyzing information using maps – as it allows me to investigate particular locations to help understand why certain trends may occur.

## About this portfolio
Below is a collection of my work for SEES 3050. It describes how I used Python and ArcGIS Pro to manipulate geospatial information (from examining attributes within a feature class through to performing an automated analysis for an entire state).

For my coursework I learnt how to create functions (to reuse later), convert CSV data to spatial data and export data according to different spatial types. Using these techniques I was able to merge data from three separate datasets and verify that my analysis agreed with separately performed analysis (also undertaken in ArcGIS Pro).

## Final project

### Household income and PM2.5 across Iowa’s 99 counties

I was interested in determining whether more deprived counties had higher levels of PM2.5 air pollution. I also wanted to ascertain whether the same counties would be highlighted if I analyzed pollution levels in adjacent counties.

### What I found

On average, the least well off quarter of counties had 7.35µg/m³ of PM2.5 – contrary to my expectations. Again, the link between income and pollution was poor. Pollution was however, found to be geographically grouped together.
Two approaches were used to select counties for further analysis. The first identified counties that were amongst the poorest (lowest income quarter) and also had amongst the highest levels of pollution. The second identified counties with below average incomes which had neighbors with highly elevated pollution levels. Five counties were highlighted using each approach. Just one county (Keokuk County) was common to both sets. As mentioned above, different income thresholds were used. For instance, Clinton County fell short of the first income threshold by just $282. Note that whilst these results show trends at a county level, they do not provide information on the pollution levels actually encountered by individual households.
