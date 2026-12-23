from app.core.pagination import PageParams, build_page


def test_page_meta() -> None:
    page = build_page(items=[1, 2], total=5, params=PageParams(page=2, page_size=2))
    assert page["items"] == [1, 2]
    assert page["page"] == 2
    assert page["total_pages"] == 3
    assert page["has_next"] is True


def test_empty_page_has_zero_total_pages() -> None:
    page = build_page(items=[], total=0, params=PageParams())
    assert page["total_pages"] == 0
    assert page["has_next"] is False


def test_offset() -> None:
    assert PageParams(page=3, page_size=20).offset == 40
