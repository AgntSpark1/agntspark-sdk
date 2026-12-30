#!/usr/bin/env python
"""
Example: Deploy an agent from a configuration dictionary.

This script demonstrates the full lifecycle:
  1. Create the SDK client
  2. Define an agent configuration
  3. Create the agent on the platform
  4. Deploy it with resource limits
  5. Verify deployment status

Run::

    AGNTSPARK_API_KEY=agnt_… OPENAI_API_KEY=sk-… python examples/deploy_agent.py
"""

from __future__ import annotations

import os
import sys

from agntspark import Client, DeployConfig, ResourceLimits


def main() -> None:
    # 1. Initialise the client (reads AGNTSPARK_API_KEY from env)
    with Client() as client:
        # Stay within the Free-plan per-replica caps (1 vCPU, 1024 MB).
        deploy_config = DeployConfig(
            replicas=1,
            resources=ResourceLimits(cpu=1.0, memory_mb=512),
            health_check_path="/health",
        )

        # 3. Create the agent (private by default; first access_key is returned once)
        print("Creating agent…")
        agent = client.agents.create(
            name="support-bot-prod",
            model="gpt-4o",
            api_key=os.environ.get("OPENAI_API_KEY"),
            system_prompt="You are a helpful customer support assistant.",
            deploy=deploy_config,
            tags=["production", "support"],
            metadata={"team": "cs", "cost_center": "ops-123"},
        )
        print(f"  ✓ Agent created: {agent.id}")
        print(f"    Status: {agent.status.value}")
        if agent.access_key:
            print("    Access key returned once; store it before leaving this process.")

        # 4. Deploy (create() with deploy= already deploys, but we can redeploy)
        if agent.status.value == "pending":
            print("Deploying agent…")
            agent = client.agents.deploy(agent.id)
            print(f"  ✓ Deployed. Status: {agent.status.value}")

        # 5. Print final state
        print(f"\nAgent URL: {agent.url or '(not yet available)'}")
        print(f"Replicas: {agent.replicas}")
        print(f"Version: {agent.version}")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
