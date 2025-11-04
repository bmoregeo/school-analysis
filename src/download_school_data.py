import random

# TODO:
# - add county boundary
# - fix school names


import geopandas as gpd
import httpx
from arcgis2geojson import arcgis2geojson
import pandas as pd
from pyproj import CRS, Transformer
from shapely.geometry import shape
from shapely.ops import transform

wgs84 = CRS('EPSG:4326')  # WGS 84 geographic CRS
mercator = CRS('EPSG:3857') # Web Mercator projected CRS
state_plane = CRS('EPSG:2284')
project = Transformer.from_crs(state_plane, wgs84, always_xy=True).transform
feet_to_meter = lambda xx, yy: (xx*0.3048, yy*0.3048)

name_swaps = pd.DataFrame([
    {'name': 'Ivy', 'formerly': 'Meriwether Lewis'},
    {'name': 'Agnor', 'formerly': 'Agnor-Hurt'},
    {'name': 'Journey', 'formerly': 'Jack Jouett'},
    {'name': 'Murray', 'formerly': 'Community Lab'},

    {'name': 'Tall Oaks', 'formerly': 'Johnson'},
    {'name': 'Sunrise', 'formerly': 'Burnley-Moran'},
    {'name': 'Summit', 'formerly': 'Clark'},
    {'name': 'Trailblazer', 'formerly': 'Venable'},

])


def get_charlottesville():
    results = []
    client = httpx.Client()
    r = client.get('https://gisweb.charlottesville.org/gisweb/rest/services/Layers/MapServer/16/query?where=1%3D1&text=&objectIds=&time=&timeRelation=esriTimeRelationOverlaps&geometry=&geometryType=esriGeometryEnvelope&inSR=&spatialRel=esriSpatialRelIntersects&distance=&units=esriSRUnit_Foot&relationParam=&outFields=*&returnGeometry=true&returnTrueCurves=false&maxAllowableOffset=&geometryPrecision=&outSR=&havingClause=&returnIdsOnly=false&returnCountOnly=false&orderByFields=&groupByFieldsForStatistics=&outStatistics=&returnZ=false&returnM=false&gdbVersion=&historicMoment=&returnDistinctValues=false&resultOffset=&resultRecordCount=&returnExtentOnly=false&sqlFormat=none&datumTransformation=&parameterValues=&rangeValues=&quantizationParameters=&featureEncoding=esriDefault&f=json')
    for feature in r.json()['features']:
        r = client.get(f'https://gisweb.charlottesville.org/gisweb/rest/services/Layers/MapServer/16/{feature['attributes']['OBJECTID']}?f=json')
        feature = arcgis2geojson(r.json()['feature'])
        feature['geometry'] = transform(project, shape(feature['geometry']))
        feature['properties']['grades'] = 'K, 1, 2, 3, 4'
        results.append(feature)
    elementary = gpd.GeoDataFrame.from_features(results).assign(level='elementary').rename(columns={'ZONE': 'name'})[['name', 'geometry', 'level', 'grades']]
    other_school_info = pd.DataFrame([
        {'grades': '5, 6', 'name': 'Walker Upper', 'level': 'elementary', 'OBJECTID': 1},
        {'grades': '7, 8', 'name': 'Charlottesville Middle', 'level': 'middle', 'OBJECTID': 1},
        {'grades': '9, 10, 11, 12', 'name': 'Charlottesville High', 'level': 'high', 'OBJECTID': 1},
    ])
    other_schools = gpd.read_file('./data/Municipal_Boundary_Area/Municipal_Boundary_Area.shp').to_crs('epsg:4326')
    other_schools = other_schools.merge(other_school_info, on='OBJECTID').drop(columns=['OBJECTID', 'created_us', 'created_da', 'last_edite', 'last_edi_1'])

    # city boundary - https://opendata.charlottesville.org/datasets/municipal-boundary-area/explore

    return pd.concat([elementary, other_schools]).assign(jurisdiction='charlottesville')

def get_albemarle_county():
    # - https://albgis.albemarle.org/gisdata/Schools/SCHOOLS_HIGH.zip
    # - https://albgis.albemarle.org/gisdata/Schools/SCHOOLS_MIDDLE.zip
    # - https://albgis.albemarle.org/gisdata/Schools/SCHOOLS_ELEMENTARY.zip

    files = [
        ('elementary', './data/SCHOOLS_ELEMENTARY/SCHOOLS_ELEMENTARY.shp', 'K, 1, 2, 3, 4, 5'),
        ('middle', './data/SCHOOLS_MIDDLE/SCHOOLS_MIDDLE.shp', '6, 7, 8'),
        ('high', './data/SCHOOLS_HIGH/SCHOOLS_HIGH.shp', '9, 10, 11, 12'),
    ]
    dfs = []
    for level, file, grades in files:
        df = gpd.read_file(file).to_crs('epsg:4326')
        df['level'] = level
        df['jurisdiction'] = 'albemarle'
        df['grades'] = grades
        dfs.append(df.rename(columns={'Dist_Name': 'name'})[['name', 'geometry', 'level', 'jurisdiction', 'grades']])
    return pd.concat(dfs)


def name_to_level(name: str) -> str:
    if 'Middle School' in name:
        return 'middle'
    elif 'High School' in name:
        return 'high'
    elif 'Elementary' in name:
        return 'elementary'
    else:
        return 'other'

def get_school_points_charlottesville() -> gpd.GeoDataFrame:
    uri = 'https://gisweb.charlottesville.org/gisweb/rest/services/Layers/MapServer/18/query?where=1%3D1&text=&objectIds=&time=&timeRelation=esriTimeRelationOverlaps&geometry=&geometryType=esriGeometryEnvelope&inSR=&spatialRel=esriSpatialRelIntersects&distance=&units=esriSRUnit_Foot&relationParam=&outFields=*&returnGeometry=true&returnTrueCurves=false&maxAllowableOffset=&geometryPrecision=&outSR=4326&havingClause=&returnIdsOnly=false&returnCountOnly=false&orderByFields=&groupByFieldsForStatistics=&outStatistics=&returnZ=false&returnM=false&gdbVersion=&historicMoment=&returnDistinctValues=false&resultOffset=&resultRecordCount=&returnExtentOnly=false&sqlFormat=none&datumTransformation=&parameterValues=&rangeValues=&quantizationParameters=&featureEncoding=esriDefault&f=geojson'
    df = gpd.GeoDataFrame.from_file(uri)
    df = df.drop(columns=['OBJECTID', 'TYPE', 'ADDRESS']).rename(columns={'NAME': 'name'})

    df['level'] = df['name'].apply(name_to_level)
    df.name = df.name.str.replace(' Elementary', '')

    df = df.merge(name_swaps, left_on='name', right_on='formerly', how='left', suffixes=('', '_f'), indicator=True)
    f = df['_merge'] == 'both'
    print(df.columns)

    df.loc[f, 'name'] = df.loc[f, 'name_f']
    df.loc[f, 'formerly'] = df.loc[f, 'formerly']
    df.drop(columns=['name_f', '_merge'], inplace=True)
    return df

def get_school_points_albemarle() -> gpd.GeoDataFrame:
    uri = 'https://albgis.albemarle.org/gisdata/Schools/SCHOOL_LOCATIONS.zip'
    df = gpd.read_file(uri).drop(columns=['CREATED_BY', 'CREATED', 'UPDATED_BY', 'UPDATED', 'GlobalID']).rename(columns={'Name': 'name', 'Type': 'level'})
    df['level'] = df['level'].str.lower()
    df.name = df.name.str.replace(' Elementary', '')

    df = df.merge(name_swaps, left_on='name', right_on='formerly', how='left', suffixes=('', '_f'), indicator=True)
    f = df['_merge'] == 'both'
    df.loc[f, 'name'] = df.loc[f, 'name_f']
    df.loc[f, 'formerly'] = df.loc[f, 'formerly']
    df.drop(columns=['name_f', '_merge'], inplace=True)
    return df.to_crs('epsg:4326')

def get_colors(i: int) -> list[str]:
    colors = [
        "rgb(166,206,227)", "rgb(31,120,180)", "rgb(178,223,138)", "rgb(51,160,44)", "rgb(251,154,153)",
        "rgb(227,26,28)", "rgb(253,191,111)", "rgb(255,127,0)", "rgb(202,178,214)", "rgb(106,61,154)",
        "rgb(255,255,153)", "rgb(177,89,40)", "rgb(141,211,199)", "rgb(255,255,179)", "rgb(190,186,218)",
        "rgb(251,128,114)", "rgb(128,177,211)", "rgb(253,180,98)", "rgb(179,222,105)", "rgb(252,205,229)",
        "rgb(217,217,217)", "rgb(188,128,189)", "rgb(204,235,197)", "rgb(255,237,111)", "rgb(166,206,227)",
        "rgb(31,120,180)", "rgb(178,223,138)", "rgb(51,160,44)", "rgb(251,154,153)",
        "rgb(227,26,28)", "rgb(253,191,111)", "rgb(255,127,0)", "rgb(202,178,214)", "rgb(106,61,154)",
        "rgb(255,255,153)", "rgb(177,89,40)", "rgb(141,211,199)", "rgb(255,255,179)", "rgb(190,186,218)",
        "rgb(251,128,114)", ]
    return colors[:i]

def main() -> None:
    # school_boundary_data = pd.concat([
    #     get_charlottesville(),
    #     get_albemarle_county()
    # ])
    # school_boundary_data['name'] = school_boundary_data['name'].str.title()
    # school_boundary_data.to_file('./data/school_boundary.gpkg', driver='GPKG')
    #
    # #school_boundary_data = gpd.read_file('./data/school_boundary.gpkg')
    # school_info = pd.DataFrame([
    #     {'name': 'Tall Oaks', 'nces_school_id': '510078000266', 'nces_district_id': '5100780', 'url': 'https://talloaks.charlottesvilleschools.org', 'vdesqp_url': 'https://schoolquality.virginia.gov/schools/tall-oaks-elementary'},
    #     {'name': 'Jackson-Via', 'nces_school_id': '510078000276', 'nces_district_id': '5100780', 'url': 'https://jackson-via.charlottesvilleschools.org', 'vdesqp_url': 'https://schoolquality.virginia.gov/schools/jackson-via-elementary'},
    #     {'name': 'Greenbrier', 'nces_school_id': '510078000275', 'nces_district_id': '5100780', 'url': 'https://greenbrier.charlottesvilleschools.org', 'vdesqp_url': 'https://schoolquality.virginia.gov/schools/greenbrier-elementary'},
    #     {'name': 'Trailblazer', 'nces_school_id': '510078002143', 'nces_district_id': '5100780', 'url': 'https://trailblazer.charlottesvilleschools.org', 'vdesqp_url': 'https://schoolquality.virginia.gov/schools/trailblazer-elementary'},
    #     {'name': 'Sunrise', 'nces_school_id': '510078000272', 'nces_district_id': '5100780', 'url': 'https://sunrise.charlottesvilleschools.org', 'vdesqp_url': 'https://schoolquality.virginia.gov/schools/sunrise-elementary'},
    #     {'name': 'Summit', 'nces_school_id': '510078002110', 'nces_district_id': '5100780', 'url': 'https://summit.charlottesvilleschools.org', 'vdesqp_url': 'https://schoolquality.virginia.gov/schools/summit-elementary'},
    #     {'name': 'Walker Upper', 'nces_school_id': '510078000279', 'nces_district_id': '5100780', 'url': 'https://walker.charlottesvilleschools.org', 'vdesqp_url': 'https://schoolquality.virginia.gov/schools/walker-upper-elementary'},
    #     {'name': 'Charlottesville Middle', 'nces_school_id': '510078000271', 'nces_district_id': '5100780', 'url': 'https://cms.charlottesvilleschools.org', 'vdesqp_url': 'https://schoolquality.virginia.gov/schools/charlottesville-middle'},
    #     {'name': 'Charlottesville High', 'nces_school_id': '510078000273', 'nces_district_id': '5100780', 'url': 'https://chs.charlottesvilleschools.org', 'vdesqp_url': 'https://schoolquality.virginia.gov/schools/charlottesville-high'},
    #
    #     {'name': 'Agnor', 'nces_school_id': '510009000002', 'nces_district_id': '5100090', 'url': 'https://aes.k12albemarle.org', 'vdesqp_url': 'https://schoolquality.virginia.gov/schools/agnor-elementary'},
    #     {'name': 'Baker-Butler', 'nces_school_id': '510009001937', 'nces_district_id': '5100090', 'url': 'https://bbes.k12albemarle.org', 'vdesqp_url': 'https://schoolquality.virginia.gov/schools/baker-butler-elementary'},
    #     {'name': 'Broadus Wood', 'nces_school_id': '510009000017', 'nces_district_id': '5100090', 'url': 'https://bwes.k12albemarle.org', 'vdesqp_url': 'https://schoolquality.virginia.gov/schools/broadus-wood-elementary'},
    #     {'name': 'Brownsville', 'nces_school_id': '510009000018', 'nces_district_id': '5100090', 'url': 'https://bes.k12albemarle.org', 'vdesqp_url': 'https://schoolquality.virginia.gov/schools/brownsville-elementary'},
    #     {'name': 'Mountain View', 'nces_school_id': '510009002173', 'nces_district_id': '5100090', 'url': 'https://mves.k12albemarle.org', 'vdesqp_url': 'https://schoolquality.virginia.gov/schools/mountain-view-elementary'},
    #     {'name': 'Crozet', 'nces_school_id': '510009000020', 'nces_district_id': '5100090', 'url': 'https://cres.k12albemarle.org', 'vdesqp_url': 'https://schoolquality.virginia.gov/schools/crozet-elementary'},
    #     {'name': 'Greer', 'nces_school_id': '510009000027', 'nces_district_id': '5100090', 'url': 'https://ges.k12albemarle.org', 'vdesqp_url': 'https://schoolquality.virginia.gov/schools/mary-carr-greer-elementary'},
    #     {'name': 'Hollymead', 'nces_school_id': '510009000022', 'nces_district_id': '5100090', 'url': 'https://hes.k12albemarle.org', 'vdesqp_url': 'https://schoolquality.virginia.gov/schools/hollymead-elementary'},
    #     {'name': 'Ivy', 'nces_school_id': '510009000028', 'nces_district_id': '5100090', 'url': 'https://ies.k12albemarle.org', 'vdesqp_url': 'https://schoolquality.virginia.gov/schools/ivy-elementary'},
    #     {'name': 'Murray', 'nces_school_id': '510009000003', 'nces_district_id': '5100090', 'url': 'https://mes.k12albemarle.org', 'vdesqp_url': 'https://schoolquality.virginia.gov/schools/virginia-l-murray-elementary'},
    #     {'name': 'Red Hill', 'nces_school_id': '510009000029', 'nces_district_id': '5100090', 'url': 'https://rhes.k12albemarle.org', 'vdesqp_url': 'https://schoolquality.virginia.gov/schools/red-hill-elementary'},
    #     {'name': 'Scottsville', 'nces_school_id': '510009001882', 'nces_district_id': '5100090', 'url': 'https://ses.k12albemarle.org', 'vdesqp_url': 'https://schoolquality.virginia.gov/schools/scottsville-elementary'},
    #     {'name': 'Stone-Robinson', 'nces_school_id': '510009000032', 'nces_district_id': '5100090', 'url': 'https://sres.k12albemarle.org', 'vdesqp_url': 'https://schoolquality.virginia.gov/schools/stone-robinson-elementary'},
    #     {'name': 'Stony Point', 'nces_school_id': '510009000033', 'nces_district_id': '5100090', 'url': 'https://spes.k12albemarle.org', 'vdesqp_url': 'https://schoolquality.virginia.gov/schools/stony-point-elementary'},
    #     {'name': 'Woodbrook', 'nces_school_id': '510009000036', 'nces_district_id': '5100090', 'url': 'https://wes.k12albemarle.org', 'vdesqp_url': 'https://schoolquality.virginia.gov/schools/woodbrook-elementary'},
    #
    #     {'name': 'Burley', 'nces_school_id': '510009000024', 'nces_district_id': '5100090', 'url': 'https://bms.k12albemarle.org', 'vdesqp_url': 'https://schoolquality.virginia.gov/schools/jackson-p-burley-middle'},
    #     {'name': 'Henley', 'nces_school_id': '510009000025', 'nces_district_id': '5100090', 'url': 'https://hms.k12albemarle.org', 'vdesqp_url': 'https://schoolquality.virginia.gov/schools/joseph-t-henley-middle'},
    #     {'name': 'Journey', 'nces_school_id': '510009000023', 'nces_district_id': '5100090', 'url': 'https://jms.k12albemarle.org', 'vdesqp_url': 'https://schoolquality.virginia.gov/schools/journey-middle'},
    #     {'name': 'Lakeside', 'nces_school_id': '510009000751', 'nces_district_id': '5100090', 'url': 'https://lakeside.k12albemarle.org', 'vdesqp_url': 'https://schoolquality.virginia.gov/schools/lakeside-middle'},
    #     {'name': 'Walton', 'nces_school_id': '510009000026', 'nces_district_id': '5100090', 'url': 'https://wms.k12albemarle.org', 'vdesqp_url': 'https://schoolquality.virginia.gov/schools/leslie-h-walton-middle'},
    #     {'name': 'Western Albemarle', 'nces_school_id': '510009000035', 'nces_district_id': '5100090', 'url': 'https://wahs.k12albemarle.org', 'vdesqp_url': 'https://schoolquality.virginia.gov/schools/western-albemarle-high'},
    #     {'name': 'Albemarle', 'nces_school_id': '510009000015', 'nces_district_id': '5100090', 'url': 'https://ahs.k12albemarle.org', 'vdesqp_url': 'https://schoolquality.virginia.gov/schools/albemarle-high'},
    #     {'name': 'Monticello', 'nces_school_id': '510009001747', 'nces_district_id': '5100090', 'url': 'https://mhs.k12albemarle.org', 'vdesqp_url': 'https://schoolquality.virginia.gov/schools/monticello-high'},
    # ])
    # school_info['nces_school_url'] = [f'https://nces.ed.gov/ccd/schoolsearch/school_detail.asp?ID={r}' for r in school_info['nces_school_id']]
    # school_info['nces_jurisdiction_url'] = [f'https://nces.ed.gov/ccd/districtsearch/district_detail.asp?DistrictID={r}' for r in school_info['nces_district_id']]
    # school_info['color'] = get_colors(len(school_info))
    # school_boundary_data = school_boundary_data.merge(school_info, on='name', how='outer')
    # school_boundary_data = school_boundary_data.merge(name_swaps, left_on='name', right_on='name', how='left', suffixes=('', '_f'), indicator=True)
    # f = school_boundary_data['_merge'] == 'both'
    # school_boundary_data.loc[f, 'formerly'] = school_boundary_data.loc[f, 'formerly']
    # school_boundary_data.drop(columns=['_merge'], inplace=True)
    #
    # school_boundary_data.to_file('./viewer/school_boundary_info.json')
    #
    # # - https://nces.ed.gov/ccd/schoolsearch/school_detail.asp?ID=510078000271
    #
    #
    # school_points = pd.concat([
    #     get_school_points_charlottesville(),
    #     get_school_points_albemarle()
    # ])
    # school_points.to_file('./viewer/school_points.json', index=False)

    gpd.read_file('./data/Municipal_Boundary_Area/Municipal_Boundary_Area.shp').to_crs('epsg:4326').to_file('./viewer/charlottesville_boundary.json', index=False)
if __name__ == "__main__":
    main()
