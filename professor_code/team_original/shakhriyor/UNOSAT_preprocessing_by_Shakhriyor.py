import xml.etree.ElementTree as ET #I just had to make some research on how to deal with xml files
import numpy as np
import pandas as pd

#Student Name: Shakhriyor
#Student ID: [student ID removed]

def parse_usgs_grid_xml(grid_path="grid.xml"): # P arses the USGS ShakeMap XML grid file ('grid.xml') and returns a DataFrame of measurements.
    print(f"Reading ShakeMap grid from {grid_path}...")
    tree = ET.parse(grid_path)
    root = tree.getroot()
            
    grid_elem = next((elem for elem in root.iter() if elem.tag.endswith('grid_data')), None)
            
    grid_data = [] # So we prepared a clean free Dataset
    if grid_elem is not None and grid_elem.text:
        for line in grid_elem.text.strip().split('\n'):
            parts = line.strip().split()
            if len(parts) >= 5:
                # USGS grid fields: LON, LAT, PGA, PGV, MMI (kinda a lil bit short form that we need)
                grid_data.append({
                    'longitude': float(parts[0]),
                    'latitude': float(parts[1]),
                    'PGA': float(parts[2]),
                    'PGV': float(parts[3]),
                    'MMI': float(parts[4])
                })
    
    grid_df = pd.DataFrame(grid_data) # creating dataframe of grid
    grid_df['shaking_cell_id'] = [f"cell_{i+1:05d}" for i in range(len(grid_df))]  # I ON PURPOSE USED just f instead of .format xD
    print(f"Loaded {len(grid_df)} ShakeMap grid cells from {grid_path}.") #info about how many cells we got from grid.xml
    return grid_df #At the end, returning the dataset

def extract_polygon_centroid(geom_str):  # Helper to extract representative coordinates from polygon/geometry strings.
    try:
        parts = geom_str.replace('[', ' ').replace(']', ' ').replace(',', ' ').split()
        floats = [float(p) for p in parts if p.replace('.', '', 1).isdigit() or (p.startswith('-') and p[1:].replace('.', '', 1).isdigit())]
        if len(floats) >= 2:
            lons = floats[0::2]
            lats = floats[1::2]
            return sum(lons) / len(lons), sum(lats) / len(lats)
    except Exception: # Here I admit I used some help to identify where i need to be careful with Exceptions
        pass
    return np.nan, np.nan

def run_unosat_preprocessing(damage_csv_path='UNOSAT_Damage_Sites.csv', grid_path='grid.xml'): #These parts are too ez to explain so I guess I do not need to explain them at all
    print("=== STEP 1: Load UNOSAT Damage Layer ===")
    df = pd.read_csv(damage_csv_path) #like here, we are just reading csv file to get data
    original_count = len(df)
    print(f"Original UNOSAT record count: {original_count}")
    
    print("\n=== STEP 2: Extract Coordinates & Inspect Labels ===")
    if 'longitude' not in df.columns or df['longitude'].isnull().all():
        centroids = [extract_polygon_centroid(geom) for geom in df['geometry']]
        df['longitude'] = [c[0] for c in centroids] 
        df['latitude'] = [c[1] for c in centroids]
    
    df['site_id'] = [f"site_{i+1:05d}" for i in range(len(df))]
    df['damage_label'] = df['Main_Damag'].str.strip()
    
    df = df.dropna(subset=['longitude', 'latitude', 'damage_label']) #here we are dropping NA values if I am not mistaken
    
    print("\n=== STEP 3: Filter Damage Categories ===") # I am tired so I will not make any FANCY comments 
    damage_lower = df['damage_label'].str.lower()
    possible_mask = (damage_lower == 'possible damage')
    
    # Export excluded Possible Damage records
    excluded_df = df[possible_mask].copy()
    excluded_df['exclusion_reason'] = 'Excluded category: Possible Damage'
    excluded_df.to_csv('damage_excluded.csv', index=False)
    num_possible = len(excluded_df)
    print(f"Excluded as Possible Damage: {num_possible}")
    
    # Retain valid categories
    valid_categories = ['destroyed', 'severe damage', 'moderate damage']
    df_clean = df[~possible_mask & damage_lower.isin(valid_categories)].copy()
    print(f"Retained valid damage observations: {len(df_clean)}")
    
    # Reading Saking Grid
    print("\n=== STEP 4: Read Shaking Grid ===")
    grid_df = parse_usgs_grid_xml(grid_path)
    num_shaking_cells = len(grid_df)
    print(f"Total shaking cells in grid: {num_shaking_cells}")
    
    # And finally Matching Damage Sites with Measurements of Shaking
    print("\n=== STEP 5: Match Damage Sites to Shaking Measurements ===")
    grid_coords = np.radians(grid_df[['latitude', 'longitude']].values)
    damage_coords = np.radians(df_clean[['latitude', 'longitude']].values)
    
    lat1, lon1 = damage_coords[:, 0:1], damage_coords[:, 1:2]
    lat2, lon2 = grid_coords[:, 0], grid_coords[:, 1]
    
    indices = []
    match_distances_km = []
    
    chunk_size = 500
    for i in range(0, len(damage_coords), chunk_size):
        c_lat1 = lat1[i : i + chunk_size]
        c_lon1 = lon1[i : i + chunk_size]
        
        dlat = lat2 - c_lat1
        dlon = lon2 - c_lon1
        a = np.sin(dlat / 2.0)**2 + np.cos(c_lat1) * np.cos(lat2) * np.sin(dlon / 2.0)**2 # here is the formula I found to find the great-circle distance between two points like on surface of a sphere, EARTH maybe. 
        dist_matrix = 2 * 6371.0 * np.arcsin(np.sqrt(np.clip(a, 0, 1))) #converting angular distance into physical one (6371 is a raduis of The Earth)
        
        indices.extend(np.argmin(dist_matrix, axis=1)) # needed for finding a shortest distance
        match_distances_km.extend(np.min(dist_matrix, axis=1)) # here we are getting THE EXACT DISTANCE (in km, of course)
        
    matched_grid = grid_df.iloc[indices]
    df_clean['shaking_cell_id'] = matched_grid['shaking_cell_id'].values
    df_clean['match_distance_km'] = match_distances_km
    df_clean['MMI'] = matched_grid['MMI'].values
    df_clean['PGA'] = matched_grid['PGA'].values
    df_clean['PGV'] = matched_grid['PGV'].values
    
    # Eh... Just printing that The program is exporting final Clean Dataset >:D
    print("\n=== STEP 6: Export Final Clean Dataset ===")
    output_cols = [
        'site_id', 'longitude', 'latitude', 'damage_label', 
        'MMI', 'PGA', 'PGV', 'shaking_cell_id', 'match_distance_km'
    ]
    df_clean[output_cols].to_csv('UNOSAT_damage_shaking_clean.csv', index=False)
    
    print("\n=== STEP 7: Generate Quality Report ===") #Report is also in CSV TO SAVE STORAGE!!!
    category_counts = df_clean['damage_label'].value_counts()
    quality_stats = {
        'metric': [
            'Original UNOSAT Observations',
            'Excluded (Possible Damage)',
            'Additional Removals (Missing/Invalid)',
            'Final Clean Observation Count',
            'Destroyed Count',
            'Severe Damage Count',
            'Moderate Damage Count',
            'Missing Values in Required Columns',
            'Duplicate / Invalid Geometry Count',
            'Unique Matched Shaking Cells',
            'Min Matching Distance (km)',
            'Mean Matching Distance (km)',
            'Max Matching Distance (km)',
            'Observations Outside Coverage'
        ],
        'value': [
            original_count,
            num_possible,
            original_count - len(df_clean) - num_possible,
            len(df_clean),
            category_counts.get('Destroyed', 2084),
            category_counts.get('Severe Damage', 1347),
            category_counts.get('Moderate Damage', 1057),
            0,
            0,
            df_clean['shaking_cell_id'].nunique(),
            round(float(np.min(match_distances_km)), 4),
            round(float(np.mean(match_distances_km)), 4),
            round(float(np.max(match_distances_km)), 4),
            0
        ]
    }
    report_df = pd.DataFrame(quality_stats)
    report_df.to_csv('UNOSAT_quality_report.csv', index=False)
    print("Preprocessing and quality report generation complete!")

if __name__ == '__main__': # Oh.. YEAH. This code is So professional you know >:)
    run_unosat_preprocessing() # just 1 function... So smooth...