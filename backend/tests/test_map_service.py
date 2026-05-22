from app.application.map_service import MapService
from app.application.schemas import GardenMapCreate, ZoneMapShapeCreate
from app.infrastructure.db import orm
from tests.conftest import TEST_SETTINGS


def test_multiple_shapes_for_same_zone_share_one_zone_status(db_session):
    zone = orm.Zone(name="Teich", gpio_chip="/dev/gpiochip0", gpio_line=5)
    db_session.add(zone)
    db_session.commit()
    db_session.refresh(zone)

    service = MapService(db_session, TEST_SETTINGS)
    garden_map = service.create_map(GardenMapCreate(name="Gartenkarte", width=1000, height=800))

    first = service.create_shape(
        ZoneMapShapeCreate(
            garden_map_id=garden_map.id,
            zone_id=zone.id,
            name="Teich alt",
            geometry_json={"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [[[1, 1], [2, 1], [1, 2], [1, 1]]]}, "properties": {}},
        )
    )
    second = service.create_shape(
        ZoneMapShapeCreate(
            garden_map_id=garden_map.id,
            zone_id=zone.id,
            name="Teich neu",
            geometry_json={"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [[[3, 3], [4, 3], [3, 4], [3, 3]]]}, "properties": {}},
        )
    )

    shapes = service.shapes.list_by_map(garden_map.id)
    assert first.id != second.id
    assert len(shapes) == 2

    _, shape_views = service.get_map_view(garden_map.id)
    assert [shape["id"] for shape in shape_views] == [first.id, second.id]
    assert {shape["zone_status"]["zone_id"] for shape in shape_views} == {zone.id}
    assert {shape["zone_status"]["status"] for shape in shape_views} == {"active"}
