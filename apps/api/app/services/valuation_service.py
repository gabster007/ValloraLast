from datetime import datetime

from arq import create_pool
from arq.connections import RedisSettings

from packages.analytics.dcf import DCFInputs, assumptions_hash, dcf_valuation, run_scenarios, sensitivity_grid
from packages.common.settings import get_settings


async def enqueue_valuation_job(payload: dict) -> str:
    settings = get_settings()
    redis = await create_pool(RedisSettings.from_dsn(settings.redis_url))
    job = await redis.enqueue_job('run_valuation', payload)
    return job.job_id


def run_valuation_sync(payload: dict) -> dict:
    inputs = DCFInputs(**payload)
    base = dcf_valuation(inputs)
    scenarios = run_scenarios(inputs)
    sensitivity = sensitivity_grid(
        inputs,
        growth_steps=[inputs.growth_rate - 0.01, inputs.growth_rate, inputs.growth_rate + 0.01],
        wacc_steps=[inputs.discount_rate - 0.01, inputs.discount_rate, inputs.discount_rate + 0.01],
    )
    return {
        'valuation_model_version': 'v1',
        'assumptions_hash': assumptions_hash(payload),
        'calculated_at': datetime.utcnow().isoformat(),
        'base': base,
        'scenarios': scenarios,
        'sensitivity': sensitivity,
    }
