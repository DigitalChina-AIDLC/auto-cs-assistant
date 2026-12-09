"""U1 测试共用 fixture：已加载的 RuleSet 和红线词典。"""

import pytest

from autocs_rules.loader import load_lexicon, load_rules
from autocs_rules.models import RedLineLexicon, RuleSet


@pytest.fixture(scope="session")
def rules() -> RuleSet:
    return load_rules()


@pytest.fixture(scope="session")
def lexicon(rules: RuleSet) -> RedLineLexicon:
    return load_lexicon(rules=rules)
