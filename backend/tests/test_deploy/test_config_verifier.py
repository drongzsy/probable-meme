"""配置回读差异比较测试。"""

from modules.deploy.config_verifier import ConfigVerifier


class TestNormalizeConfig:
    def test_basic_normalize(self):
        result = ConfigVerifier._normalize_config("sysname R1\ninterface GigabitEthernet0/0/1")
        assert result == {"sysname r1", "interface gigabitethernet0/0/1"}

    def test_skips_comments_empty_lines_and_watermarks(self):
        result = ConfigVerifier._normalize_config("# comment\n! comment\n# [SIM-ENV] tag\n\nsysname R1")
        assert result == {"sysname r1"}

    def test_normalizes_whitespace(self):
        assert ConfigVerifier._normalize_config("  sysname  R1  ") == {"sysname r1"}


class TestCompareConfig:
    def test_structured_diff_groups_added_removed_and_changed_lines(self):
        diff = ConfigVerifier.compare("sysname R1\ninterface GE0/0/1", "sysname R2\ninterface GE0/0/1")
        assert diff == {
            "added": ["sysname r2"],
            "removed": ["sysname r1"],
            "changed": [],
        }

    def test_identical(self):
        assert ConfigVerifier._compare_config("SYSNAME R1", "sysname r1") is None

    def test_missing_lines(self):
        diff = ConfigVerifier._compare_config("sysname R1\ninterface GE0/0/1", "sysname R1")
        assert diff is not None and "缺失" in diff

    def test_extra_lines(self):
        diff = ConfigVerifier._compare_config("sysname R1", "sysname R1\nundo interface GE0/0/1")
        assert diff is not None and "多余" in diff
