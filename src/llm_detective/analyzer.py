from __future__ import annotations

from typing import List, Optional

from llm_detective.models import Response, Riddle, AnalysisResult, Fingerprint
from llm_detective.detectors.registry import DetectorRegistry
from llm_detective.detectors.base import DetectionResult
from llm_detective.config import AnalysisConfig
from llm_detective.strategies.confidence import ConfidenceStrategy

# 导入检测器以触发注册
import llm_detective.detectors.gpt4
import llm_detective.detectors.gpt35
import llm_detective.detectors.llama


# API model names that each fingerprint detector is able to verify.
_MODEL_FAMILIES = (
    ("gpt-4", "gpt-4"),
    ("gpt-3.5", "gpt-3.5"),
    ("gpt-35", "gpt-3.5"),  # Azure-style naming, e.g. gpt-35-turbo
    ("llama", "llama"),
)


def detectors_for_model(model: str) -> List[str]:
    """Map an API model name to the fingerprint detector that should verify it.

    Raises:
        ValueError: when no fingerprint exists for the requested model.
    """
    normalized = (model or "").strip().lower()
    for marker, detector_name in _MODEL_FAMILIES:
        if marker in normalized:
            return [detector_name]

    supported = ", ".join(f"*{marker}*" for marker, _ in _MODEL_FAMILIES)
    raise ValueError(
        f"No fingerprint detector for model '{model}'. "
        f"Supported model families: {supported}."
    )


def analyze_responses(
    responses: List[Response],
    riddles: List[Riddle],
    enabled_detectors: Optional[List[str]] = None,
) -> AnalysisResult:
    """Analyze responses against the configured fingerprint detectors.

    When ``enabled_detectors`` is omitted, every registered detector is used.
    The CLI passes the detector selected from ``--model`` so the verdict is
    tied to the model the caller is actually trying to verify.
    """
    # 转换为新格式
    fingerprints = []
    for riddle in riddles:
        fingerprint = Fingerprint(
            id=riddle.id,
            prompt=riddle.prompt,
            weight=riddle.weight,
            patterns={
                "gpt-4": riddle.gpt4_patterns,
                "gpt-3.5": riddle.gpt35_patterns,
                "llama": riddle.llama_patterns
            }
        )
        fingerprints.append(fingerprint)

    config = AnalysisConfig(enabled_detectors=enabled_detectors)
    return analyze_with_fingerprints(responses, fingerprints, config)

def analyze_with_fingerprints(
    responses: List[Response],
    fingerprints: List[Fingerprint],
    config: Optional[AnalysisConfig] = None
) -> AnalysisResult:
    """使用新架构分析响应"""
    if config is None:
        config = AnalysisConfig()

    # 获取检测器
    if config.enabled_detectors:
        detectors = [DetectorRegistry.get(name) for name in config.enabled_detectors]
        detectors = [d for d in detectors if d is not None]
    else:
        detectors = DetectorRegistry.get_all()

    if not detectors:
        return AnalysisResult(
            verdict="FRAUD",
            confidence=0.0,
            details="No detectors available",
            matched_model="unknown"
        )

    # 为每个检测器计算总分
    fingerprint_map = {f.id: f for f in fingerprints}
    detector_scores = {d.model_name: {"score": 0.0, "total": 0.0} for d in detectors}

    for response in responses:
        fingerprint = fingerprint_map.get(response.riddle_id)
        if not fingerprint:
            continue

        for detector in detectors:
            patterns = fingerprint.patterns.get(detector.model_name, [])
            if patterns:
                result = detector.detect(response.content, patterns)
                detector_scores[detector.model_name]["score"] += result.score * fingerprint.weight
                detector_scores[detector.model_name]["total"] += fingerprint.weight

    # 计算每个检测器的最终得分
    detection_results = []
    for detector in detectors:
        scores = detector_scores[detector.model_name]
        final_score = scores["score"] / scores["total"] if scores["total"] > 0 else 0
        detection_results.append(
            DetectionResult(
                model_name=detector.model_name,
                score=final_score,
                matched_patterns=[]
            )
        )

    # 使用策略分析结果
    strategy = ConfidenceStrategy()
    return strategy.analyze(detection_results, config)
