"""Small geography helpers for Uttarakhand.

The polygon and district centroids below are hand-simplified approximations used
only for masking the grid and labelling cells. For an official boundary, swap in a
GADM / Survey of India GeoJSON (see README).
"""
import math

# (lon, lat) - simplified outline of Uttarakhand
STATE_POLYGON = [
    (77.57, 30.40), (77.75, 30.85), (78.15, 31.05), (78.55, 31.30), (79.00, 31.40),
    (79.40, 31.10), (79.85, 30.95), (80.20, 30.60), (80.55, 30.45), (81.03, 30.18),
    (80.70, 29.80), (80.45, 29.45), (80.25, 29.05), (80.10, 28.72), (79.60, 28.75),
    (79.10, 29.10), (78.75, 29.35), (78.35, 29.45), (78.10, 29.80), (77.85, 30.10),
]

# name: (lon, lat) approximate district centre
DISTRICTS = {
    "Uttarkashi": (78.45, 30.73), "Chamoli": (79.33, 30.40), "Rudraprayag": (79.00, 30.28),
    "Tehri Garhwal": (78.50, 30.38), "Dehradun": (78.03, 30.32), "Haridwar": (78.16, 29.95),
    "Pauri Garhwal": (78.78, 30.15), "Pithoragarh": (80.22, 29.58), "Bageshwar": (79.77, 29.84),
    "Almora": (79.65, 29.60), "Nainital": (79.45, 29.38), "Champawat": (80.09, 29.33),
    "Udham Singh Nagar": (79.52, 28.99),
}


def in_state(lat, lon):
    inside = False
    pts = STATE_POLYGON
    j = len(pts) - 1
    for i in range(len(pts)):
        xi, yi = pts[i]
        xj, yj = pts[j]
        if (yi > lat) != (yj > lat) and lon < (xj - xi) * (lat - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def nearest_district(lat, lon):
    best, best_d = None, 1e9
    for name, (dlon, dlat) in DISTRICTS.items():
        d = (lat - dlat) ** 2 + ((lon - dlon) * math.cos(math.radians(lat))) ** 2
        if d < best_d:
            best, best_d = name, d
    return best


def cell_center(lat, lon, step):
    return (math.floor(lat / step) * step + step / 2, math.floor(lon / step) * step + step / 2)


def cell_id(lat, lon):
    return f"{lat:.3f}_{lon:.3f}"


def grid_cells(step):
    """All cell centres whose centre lies inside the state outline."""
    out = []
    lats = [p[1] for p in STATE_POLYGON]
    lons = [p[0] for p in STATE_POLYGON]
    lat = math.floor(min(lats) / step) * step + step / 2
    while lat < max(lats):
        lon = math.floor(min(lons) / step) * step + step / 2
        while lon < max(lons):
            if in_state(lat, lon):
                out.append((round(lat, 3), round(lon, 3)))
            lon += step
        lat += step
    return out
