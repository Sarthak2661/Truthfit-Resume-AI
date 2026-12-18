import json
import re

from pydantic import ValidationError

from source.ai.prompts import build_resume_analysis_prompt
from source.ai.providers import LLMConfig, ProviderResponse, call_llm_with_retry
from source.ai.errors import ProviderError, ProviderResponseError
from source.ai.schemas import validate_llm_analysis_result
from source.services.observability import log_warning, new_request_id, timed_operation


def extract_json(text: str) -> dict:
    if not text:
        raise json.JSONDecodeError("Empty response", "", 0)

    text = text.strip()
    text = re.sub(r"^```json\s*", "", text)
    text = re.sub(r"^```\s*", "", text)
    text = re.sub(r"\s*```$", "", text)

    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match:
        text = match.group(0)

    return json.loads(text)


def generate_resume_analysis(
    resume_text: str,
    job_description: str,
    include_cover_letter: bool = False,
    user_projects: str = "",
    provider: str = "Gemini",
    model: str = "gemini-3.8-flash",
    api_key: str = "",
    with_metadata: bool = False,
    formatting_guidance: str = "",
) -> dict:
    request_id = new_request_id()
    resume_text = resume_text[:8000]
    job_description = job_description[:7000]
    user_projects = user_projects[:5000]

    prompt = build_resume_analysis_prompt(
        resume_text=resume_text,
        job_description=job_description,
        include_cover_letter=include_cover_letter,
        user_projects=user_projects,
    )

    if formatting_guidance:
        prompt += "\n\n" + formatting_guidance

    try:
        with timed_operation(
            "analysis_generation",
            request_id=request_id,
            provider=provider,
            model=model,
            resume_chars=len(resume_text),
            jd_chars=len(job_description),
            project_chars=len(user_projects),
            cover_letter=include_cover_letter,
        ):
            provider_response = call_llm_with_retry(
                prompt,
                LLMConfig(provider=provider, model=model, api_key=api_key),
                include_usage=True,
            )
        if isinstance(provider_response, str):
            provider_response = ProviderResponse(
                text=provider_response,
                provider=provider,
                requested_model=model,
                actual_model=model,
            )
        analysis = validate_llm_analysis_result(extract_json(provider_response.text))
        if not with_metadata:
            return analysis
        return {
            "analysis": analysis,
            "usage": {
                "provider": provider_response.provider,
                "requested_model": provider_response.requested_model,
                "actual_model": provider_response.actual_model,
                "input_tokens": provider_response.input_tokens,
                "output_tokens": provider_response.output_tokens,
                "estimated_cost_micros": provider_response.estimated_cost_micros,
                "prompt_chars": len(prompt),
                "response_chars": len(provider_response.text),
            },
        }

    except json.JSONDecodeError as exc:
        log_warning(
            "analysis_json_parse_failed",
            request_id=request_id,
            provider=provider,
            model=model,
            error_type=exc.__class__.__name__,
        )
        raise ProviderResponseError(
            f"{provider} returned invalid JSON.",
            provider=provider,
            model=model,
        ) from exc

    except ValidationError as exc:
        log_warning(
            "analysis_schema_validation_failed",
            request_id=request_id,
            provider=provider,
            model=model,
            error_type=exc.__class__.__name__,
        )
        raise ProviderResponseError(
            f"{provider} returned JSON that did not match the analysis schema.",
            provider=provider,
            model=model,
        ) from exc

    except ProviderError:
        raise
    except Exception as exc:
        log_warning(
            "analysis_generation_failed",
            request_id=request_id,
            provider=provider,
            model=model,
            error_type=exc.__class__.__name__,
        )
        raise ProviderError(str(exc), provider=provider, model=model) from exc
