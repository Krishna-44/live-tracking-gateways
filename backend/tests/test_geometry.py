from app.geometry.svg_parser import parse_svg


SAMPLE_SVG = """<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'>
  <rect x='0' y='0' width='40' height='100' data-kind='zone' data-name='Loading'/>
  <rect x='40' y='0' width='40' height='100' data-kind='zone' data-name='Machine Line A'/>
  <rect x='10' y='10' width='10' height='10' data-kind='machine' data-name='M1'/>
  <polyline points='5,5 20,5 35,5' data-kind='lane' data-name='LaneA'/>
</svg>"""


def test_svg_parser_normalises_to_factory_metres():
    g = parse_svg(SAMPLE_SVG, target_width=60.0, target_height=40.0)
    assert g.width == 60.0 and g.height == 40.0
    assert len(g.zones) == 2
    assert len(g.machines) == 1
    assert len(g.lanes) == 1
    # First zone should now span the leftmost 24m of a 60m factory
    z = g.zones[0]
    xs = [p[0] for p in z.points]
    assert min(xs) == 0.0 and max(xs) == 24.0
