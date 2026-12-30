#!/usr/bin/env python
"""
Example: Deploy multiple agents in parallel using asyncio.

This script demonstrates the async API by creating several agents
concurrently. Account quotas still apply: Free allows 3 agents and
3 running replicas in total.

Run::

    AGNTSPARK_API_KEY=agnt_… OPENAI_API_KEY=sk-… python examples/multi_deploy.py
"""

from __future__ import annotations

import asyncio
import os
import sys

from agntspark import Client, DeployConfig, ResourceLimits
from agntspark.exceptions import AgntSparkError


# Two agents × 1 replica fits the Free plan's 3-agent / 3-replica caps.
AGENT_CONFIGS = [
    {
        "name": "research-agent",
        "model": "claude-3-5-sonnet-20241022",
        "system_prompt": "You are a research assistant that finds and summarises academic papers.",
        "provider_env": "ANTHROPIC_API_KEY",
    },
    {
        "name": "summarisation-agent",
        "model": "gpt-4o-mini",
        "system_prompt": "Summarise long documents into concise bullet points.",
        "provider_env": "OPENAI_API_KEY",
    },
]


async def deploy_one(client: Client, config: dict) -> str:
    """Create and deploy a single agent and return its ID."""
    name = config["name"]
    try:
        deploy_config = DeployConfig(
            replicas=1,
            resources=ResourceLimits(cpu=1.0, memory_mb=512),
        )

        agent = await client.agents.create_async(
            name=name,
            model=config["model"],
            api_key=os.environ.get(config["provider_env"]),
            system_prompt=config["system_prompt"],
            deploy=deploy_config,
            tags=["batch-deploy"],
        )

        print(f"  ✓ {name}: created → {agent.id} status={agent.status.value}")
        return agent.id

    except AgntSparkError as e:
        print(f"  ✗ {name}: failed — {e}")
        return ""


async def main() -> None:
    print(f"Deploying {len(AGENT_CONFIGS)} agents in parallel…\n")

    async with Client() as client:
        tasks = [deploy_one(client, cfg) for cfg in AGENT_CONFIGS]
        results = await asyncio.gather(*tasks)

    successful = [r for r in results if r]
    failed = len(results) - len(successful)

    print(f"\n{'='*50}")
    print(f"Deployment complete: {len(successful)} succeeded, {failed} failed")
    for i, cfg in enumerate(AGENT_CONFIGS):
        status = "✓" if results[i] else "✗"
        print(f"  {status} {cfg['name']}: {results[i] or 'FAILED'}")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nDeployment cancelled.")
        sys.exit(1)
