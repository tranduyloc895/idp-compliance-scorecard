"""Route /scores: các path cố định phải đăng ký trước /scores/{namespace} (audit 5.3)."""

from __future__ import annotations

from app.api.routes.scores import router


def test_fixed_paths_registered_before_namespace_catch_all():
    paths = [r.path for r in router.routes]
    catch_all = paths.index("/scores/{namespace}")
    for fixed in ("/scores/history", "/scores/workloads", "/scores/infrastructure"):
        assert paths.index(fixed) < catch_all, fixed
