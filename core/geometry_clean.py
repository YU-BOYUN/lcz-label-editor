from math import hypot

from shapely.geometry import MultiPolygon, Polygon


def _point_line_distance(point, start, end):
    px, py = point
    ax, ay = start
    bx, by = end
    dx, dy = bx - ax, by - ay
    if dx == 0 and dy == 0:
        return hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    qx, qy = ax + t * dx, ay + t * dy
    return hypot(px - qx, py - qy)


def _dedupe_ring(coords, eps):
    cleaned = []
    for x, y in coords:
        point = (round(float(x), 6), round(float(y), 6))
        if not cleaned or hypot(point[0] - cleaned[-1][0], point[1] - cleaned[-1][1]) >= eps:
            cleaned.append(point)
    if len(cleaned) > 1 and hypot(cleaned[0][0] - cleaned[-1][0], cleaned[0][1] - cleaned[-1][1]) < eps:
        cleaned.pop()
    return cleaned


def _remove_collinear(coords, distance_eps):
    if len(coords) <= 3:
        return coords
    changed = True
    current = list(coords)
    while changed and len(current) > 3:
        changed = False
        result = []
        n = len(current)
        for i, point in enumerate(current):
            prev_point = current[(i - 1) % n]
            next_point = current[(i + 1) % n]
            if _point_line_distance(point, prev_point, next_point) <= distance_eps:
                changed = True
                continue
            result.append(point)
        if len(result) >= 3:
            current = result
        else:
            break
    return current


def vertex_count(geometry):
    if geometry.is_empty:
        return 0
    geoms = polygonal_parts(geometry)
    total = 0
    for geom in geoms:
        total += max(0, len(geom.exterior.coords) - 1)
        for interior in geom.interiors:
            total += max(0, len(interior.coords) - 1)
    return total


def polygonal_parts(geometry, min_area=0.0):
    if geometry is None or geometry.is_empty:
        return []
    if geometry.geom_type == "Polygon":
        return [geometry] if geometry.area >= min_area else []
    if geometry.geom_type == "MultiPolygon":
        return [part for part in geometry.geoms if part.area >= min_area]
    if hasattr(geometry, "geoms"):
        parts = []
        for part in geometry.geoms:
            parts.extend(polygonal_parts(part, min_area=min_area))
        return parts
    return []


def polygonal_geometry(geometry, min_area=0.0):
    parts = polygonal_parts(geometry, min_area=min_area)
    if not parts:
        return geometry
    return parts[0] if len(parts) == 1 else MultiPolygon(parts)


def make_valid_geometry(geometry):
    if geometry.is_valid:
        return geometry
    try:
        from shapely import make_valid

        fixed = make_valid(geometry)
    except Exception:
        fixed = geometry.buffer(0)
    if fixed.is_empty:
        return geometry
    return fixed


def clean_vertices(geometry, eps=0.5, collinear_eps=0.45):
    geometry = make_valid_geometry(geometry)
    if geometry.is_empty:
        return geometry
    geometry = polygonal_geometry(geometry)
    if geometry.geom_type == "MultiPolygon":
        parts = [clean_vertices(part, eps=eps, collinear_eps=collinear_eps) for part in geometry.geoms]
        parts = [part for part in parts if not part.is_empty and part.area > 0]
        if not parts:
            return geometry
        return max(parts, key=lambda g: g.area) if len(parts) == 1 else geometry.__class__(parts)
    if geometry.geom_type != "Polygon":
        return geometry

    exterior = _dedupe_ring(list(geometry.exterior.coords)[:-1], eps)
    exterior = _remove_collinear(exterior, collinear_eps)
    if len(exterior) < 3:
        return geometry

    interiors = []
    for ring in geometry.interiors:
        inner = _dedupe_ring(list(ring.coords)[:-1], eps)
        inner = _remove_collinear(inner, collinear_eps)
        if len(inner) >= 3:
            interiors.append(inner)
    candidate = Polygon(exterior, interiors)
    candidate = make_valid_geometry(candidate)
    if candidate.is_empty or not candidate.is_valid or candidate.area <= 0:
        return geometry
    return candidate


def clean_geometry(geometry, simplify_tolerance=0.75, max_vertices=500, eps=0.5):
    geometry = clean_vertices(geometry, eps=eps)
    if simplify_tolerance > 0:
        simplified = geometry.simplify(float(simplify_tolerance), preserve_topology=True)
        simplified = clean_vertices(simplified, eps=eps)
        if not simplified.is_empty and simplified.is_valid and simplified.area > 0:
            geometry = simplified

    if max_vertices and vertex_count(geometry) > max_vertices:
        tolerance = max(float(simplify_tolerance), 0.75)
        best = geometry
        while vertex_count(best) > max_vertices and tolerance <= 16.0:
            candidate = geometry.simplify(tolerance, preserve_topology=True)
            candidate = clean_vertices(candidate, eps=eps)
            if not candidate.is_empty and candidate.is_valid and candidate.area > 0:
                best = candidate
            tolerance *= 1.35
        geometry = best
    return clean_vertices(geometry, eps=eps)
