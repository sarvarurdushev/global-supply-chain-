import xml.etree.ElementTree as ET
import numpy as np
import pandas as pd

def parse_usgs_grid_xml(grid_path):
    print(f"Reading ShakeMap grid from {grid_path}...")
    tree = ET.parse(grid_path)
    root = tree.getroot()
            
    # Find grid_data element
    grid_elem = None
    for elem in root.iter():
        if elem.tag.endswith('grid_data'):
            grid_elem = elem
            break
            
    grid_data = []
    if grid_elem is not None and grid_elem.text:
        lines = grid_elem.text.strip().split('\n')
        for line in lines:
            parts = line.strip().split()
            if len(parts) >= 5:
                # USGS grid_field: LON, LAT, PGA, PGV, MMI
                lon, lat, pga, pgv, mmi = float(parts[0]), float(parts[1]), float(parts[2]), float(parts[3]), float(parts[4])
                grid_data.append({'latitude': lat, 'longitude': lon, 'MMI': mmi, 'PGA': pga, 'PGV': pgv})
    
    grid_df = pd.DataFrame(grid_data)
    grid_df['shaking_cell_id'] = [f"cell_{i+1:05d}" for i in range(len(grid_df))]
    print(f"Loaded {len(grid_df)} ShakeMap grid cells.")
    return grid_df

def run_preprocessing(damage_csv_path, grid_path):
    print("=== STEP 1: Load Damage Layer ===")
    df = pd.read_csv(damage_csv_path)
    initial_count = len(df)
    print(f"Original record count: {initial_count}")
    
    print("\n=== STEP 2: Extract Coordinates from Geometry ===")
    lons = []
    lats = []
    for geom in df['geometry']:
        try:
            # Clean string and extract numbers for coordinates
            parts = geom.replace('[', ' ').replace(']', ' ').replace(',', ' ').split()
            floats = [float(p) for p in parts if p.replace('.', '', 1).isdigit() or (p.startswith('-') and p[1:].replace('.', '', 1).isdigit())]
            if len(floats) >= 2:
                poly_lons = floats[0::2]
                poly_lats = floats[1::2]
                lons.append(sum(poly_lons) / len(poly_lons))
                lats.append(sum(poly_lats) / len(poly_lats))
            else:
                lons.append(np.nan)
                lats.append(np.nan)
        except Exception:
            lons.append(np.nan)
            lats.append(np.nan)
            
    df['longitude'] = lons
    df['latitude'] = lats
    df['site_id'] = [f"site_{i+1:05d}" for i in range(len(df))]
    df['Main_Damag'] = df['Damage']
    
    df = df.dropna(subset=['longitude', 'latitude', 'Main_Damag'])
    print(f"Records after cleaning: {len(df)}")
    
    print("\n=== STEP 3: Filter Damage Labels ===")
    possible_mask = df['Main_Damag'].str.strip().str.lower() == 'possible damage'
    df_possible = df[possible_mask].copy()
    df_possible.to_csv('damage_excluded.csv', index=False)
    
    valid_categories = ['moderate damage', 'severe damage', 'destroyed']
    df_clean = df[~possible_mask].copy()
    df_clean = df_clean[df_clean['Main_Damag'].str.strip().str.lower().isin(valid_categories)]
    print(f"Valid damage sites: {len(df_clean)}")
    
    print("\n=== STEP 4: Read Shaking Grid ===")
    grid_df = parse_usgs_grid_xml(grid_path)
    
    print("\n=== STEP 5: Match Damage Sites to Shaking Measurements ===")
    grid_coords = np.radians(grid_df[['latitude', 'longitude']].values)
    damage_coords = np.radians(df_clean[['latitude', 'longitude']].values)
    
    lat1, lon1 = damage_coords[:, 0:1], damage_coords[:, 1:2]
    lat2, lon2 = grid_coords[:, 0], grid_coords[:, 1]
    
    indices = []
    match_distances_km = []
    
    # Process in chunks
    for i in range(0, len(damage_coords), 500):
        c_lat1 = lat1[i:i+500]
        c_lon1 = lon1[i:i+500]
        
        dlat = lat2 - c_lat1
        dlon = lon2 - c_lon1
        a = np.sin(dlat/2.0)**2 + np.cos(c_lat1) * np.cos(lat2) * np.sin(dlon/2.0)**2
        dist_matrix = 2 * 6371.0 * np.arcsin(np.sqrt(np.clip(a, 0, 1)))
        
        indices.extend(np.argmin(dist_matrix, axis=1))
        match_distances_km.extend(np.min(dist_matrix, axis=1))
        
    df_clean['shaking_cell_id'] = grid_df.iloc[indices]['shaking_cell_id'].values
    df_clean['match_distance'] = match_distances_km
    df_clean['MMI'] = grid_df.iloc[indices]['MMI'].values
    df_clean['PGA'] = grid_df.iloc[indices]['PGA'].values
    df_clean['PGV'] = grid_df.iloc[indices]['PGV'].values
    df_clean['damage_label'] = df_clean['Main_Damag']
    
    print("\n=== STEP 6: Export Output ===")
    output_cols = ['site_id', 'longitude', 'latitude', 'damage_label', 'MMI', 'PGA', 'PGV', 'shaking_cell_id', 'match_distance']
    df_clean[output_cols].to_csv('damage_shaking_clean.csv', index=False)
    print("Successfully exported damage_shaking_clean.csv and damage_excluded.csv!")

if __name__ == '__main__':
    run_preprocessing('Consolidated_NGA_Damage_Zones_20150507 (1).csv', 'grid.xml')