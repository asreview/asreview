import json
import os
from itertools import product
from pathlib import Path

import pytest

import asreview as asr
from asreview.extensions import extensions
from asreview.models.balancers import Balanced
from asreview.models.queriers import Max
from asreview.utils import _read_config_file

try:
    import tomllib
except ImportError:
    import tomli as tomllib

classifier_parameters = {
    "nb": {"alpha": 3.822},
    "rf": {"n_estimators": 50},
    "svm": {"loss": "squared_hinge", "C": 0.15},
    "logistic": {"C": 0.1},
}

feature_extractor_parameters = {
    "tfidf": {
        "ngram_range": (1, 2),
        "sublinear_tf": True,
        "min_df": 1,
        "max_df": 0.9,
    },
    "onehot": {"ngram_range": (1, 2)},
}

# Get all classifiers and feature extractors from ASReview, filtering contrib models
classifiers = [cls for cls in extensions("models.classifiers")]
feature_extractors = [fe for fe in extensions("models.feature_extractors")]

# Generate all combinations of classifier and feature extractor
pairs = list(product(classifiers, feature_extractors))

test_ids = [
    f"{classifier.name}__{feature_extractor.name}"
    for classifier, feature_extractor in pairs
]


@pytest.mark.parametrize("classifier, feature_extractor", pairs, ids=test_ids)
def test_alc_to_and_from_meta(classifier, feature_extractor):
    alc1 = asr.ActiveLearningCycle(
        classifier=classifier.load()(**classifier_parameters.get(classifier.name)),
        feature_extractor=feature_extractor.load()(
            **feature_extractor_parameters.get(feature_extractor.name)
        ),
        balancer=Balanced(ratio=5),
        querier=Max(),
    )

    alc2_meta = asr.ActiveLearningCycleData(
        classifier=classifier.name,
        classifier_param=classifier_parameters.get(classifier.name),
        feature_extractor=feature_extractor.name,
        feature_extractor_param=feature_extractor_parameters.get(
            feature_extractor.name
        ),
        balancer="balanced",
        balancer_param={"ratio": 5},
        querier="max",
    )

    alc1_meta = alc1.to_meta()

    alc1_from_meta = asr.ActiveLearningCycle.from_meta(alc1_meta)

    alc2_from_meta = asr.ActiveLearningCycle.from_meta(alc2_meta)

    assert (
        alc1.classifier.name
        == alc1_from_meta.classifier.name
        == alc2_from_meta.classifier.name
    ), "Classifier names do not match"
    assert (
        alc1.classifier.get_params()
        == alc1_from_meta.classifier.get_params()
        == alc2_from_meta.classifier.get_params()
    ), "Classifier parameters do not match"

    assert (
        alc1.feature_extractor.name
        == alc1_from_meta.feature_extractor.name
        == alc2_from_meta.feature_extractor.name
    ), "Feature extractor names do not match"
    assert (
        alc1.feature_extractor.get_params(deep=False)
        == alc1_from_meta.feature_extractor.get_params(deep=False)
        == alc2_from_meta.feature_extractor.get_params(deep=False)
    ), "Feature extractor parameters do not match"

    assert (
        alc1.balancer.name
        == alc1_from_meta.balancer.name
        == alc2_from_meta.balancer.name
    ), "Balancer names do not match"
    assert (
        alc1.balancer.get_params()
        == alc1_from_meta.balancer.get_params()
        == alc2_from_meta.balancer.get_params()
    ), "Balancer parameters do not match"

    assert (
        alc1.querier.name == alc1_from_meta.querier.name == alc2_from_meta.querier.name
    ), "Querier names do not match"
    assert (
        alc1.querier.get_params()
        == alc1_from_meta.querier.get_params()
        == alc2_from_meta.querier.get_params()
    ), "Querier parameters do not match"


@pytest.mark.parametrize("classifier, feature_extractor", pairs, ids=test_ids)
def test_alc_to_and_from_file(tmpdir, classifier, feature_extractor):
    alc1 = asr.ActiveLearningCycle(
        classifier=classifier.load()(**classifier_parameters.get(classifier.name)),
        feature_extractor=feature_extractor.load()(
            **feature_extractor_parameters.get(feature_extractor.name)
        ),
        balancer=Balanced(ratio=5),
        querier=Max(),
    )

    alc2_meta = asr.ActiveLearningCycleData(
        classifier=classifier.name,
        classifier_param=classifier_parameters.get(classifier.name),
        feature_extractor=feature_extractor.name,
        feature_extractor_param=feature_extractor_parameters.get(
            feature_extractor.name
        ),
        balancer="balanced",
        balancer_param={"ratio": 5},
        querier="max",
    )

    meta_file_path = Path(tmpdir, "alc1.json")
    alc1.to_file(meta_file_path)
    alc1_from_file = asr.ActiveLearningCycle.from_file(meta_file_path)

    alc2_from_meta = asr.ActiveLearningCycle.from_meta(alc2_meta)

    assert (
        alc1.classifier.name
        == alc1_from_file.classifier.name
        == alc2_from_meta.classifier.name
    ), "Classifier names do not match"
    assert (
        alc1.classifier.get_params()
        == alc1_from_file.classifier.get_params()
        == alc2_from_meta.classifier.get_params()
    ), "Classifier parameters do not match"

    assert (
        alc1.feature_extractor.name
        == alc1_from_file.feature_extractor.name
        == alc2_from_meta.feature_extractor.name
    ), "Feature extractor names do not match"

    assert (
        alc1.feature_extractor.get_params(deep=False)
        == alc1_from_file.feature_extractor.get_params(deep=False)
        == alc2_from_meta.feature_extractor.get_params(deep=False)
    ), "Feature extractor parameters do not match"

    assert (
        alc1.balancer.name
        == alc1_from_file.balancer.name
        == alc2_from_meta.balancer.name
    ), "Balancer names do not match"
    assert (
        alc1.balancer.get_params()
        == alc1_from_file.balancer.get_params()
        == alc2_from_meta.balancer.get_params()
    ), "Balancer parameters do not match"

    assert (
        alc1.querier.name == alc1_from_file.querier.name == alc2_from_meta.querier.name
    ), "Querier names do not match"
    assert (
        alc1.querier.get_params()
        == alc1_from_file.querier.get_params()
        == alc2_from_meta.querier.get_params()
    ), "Querier parameters do not match"


def test_alc_from_toml_file(tmpdir):
    fp = Path(tmpdir, "cycle.toml")
    fp.write_text('querier = "max"\nclassifier = "nb"\n')

    cycle = asr.ActiveLearningCycle.from_file(fp)

    assert cycle.querier.name == "max"
    assert cycle.classifier.name == "nb"


def test_alc_from_toml_file_with_loader(tmpdir):
    # Suffix must not be .toml. Opening every .toml in binary mode would
    # let this pass without treating tomllib.load / tomli.load as binary.
    fp = Path(tmpdir, "cycle.txt")
    fp.write_text('querier = "max"\nclassifier = "nb"\n')

    cycle = asr.ActiveLearningCycle.from_file(fp, load=tomllib.load)

    assert cycle.querier.name == "max"
    assert cycle.classifier.name == "nb"


def test_read_config_file_toml(tmpdir):
    fp = Path(tmpdir, "cycle.toml")
    fp.write_text('querier = "max"\nclassifier = "nb"\n')

    config = _read_config_file(fp)

    assert config["querier"] == "max"
    assert config["classifier"] == "nb"


def test_read_config_file_custom_text_loader_receives_str(tmpdir):
    fp = Path(tmpdir, "cycle.toml")
    fp.write_text('querier = "max"\nclassifier = "nb"\n')

    def load(f):
        assert "b" not in f.mode
        contents = f.read()
        assert isinstance(contents, str)
        return tomllib.loads(contents)

    config = _read_config_file(fp, load=load)

    assert config == {"querier": "max", "classifier": "nb"}


def test_read_config_file_unknown_suffix(tmpdir):
    fp = Path(tmpdir, "cycle.yaml")
    fp.write_text("querier: max\n")

    with pytest.raises(ValueError, match="Unsupported file format: .yaml"):
        _read_config_file(fp)


def test_read_config_file_tomli_load_opens_binary(tmpdir, monkeypatch):
    import sys
    import types

    fp = Path(tmpdir, "cycle.txt")
    fp.write_text('querier = "max"\nclassifier = "nb"\n')

    def tomli_load(f):
        raw = f.read()
        assert isinstance(raw, bytes)
        return tomllib.loads(raw.decode())

    fake_tomli = types.ModuleType("tomli")
    fake_tomli.load = tomli_load
    monkeypatch.setitem(sys.modules, "tomli", fake_tomli)

    config = _read_config_file(fp, load=tomli_load)

    assert config["querier"] == "max"
    assert config["classifier"] == "nb"


def test_alc_from_file_descriptor_with_loader(tmpdir):
    # from_file(fd, load=...) accepted an open file descriptor before the
    # config reader moved into _read_config_file; keep that working.
    fp = Path(tmpdir, "cycle.json")
    fp.write_text('{"querier": "max"}')

    fd = os.open(fp, os.O_RDONLY)
    cycle = asr.ActiveLearningCycle.from_file(fd, load=json.load)

    assert cycle.querier.name == "max"
