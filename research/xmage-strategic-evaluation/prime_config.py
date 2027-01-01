"""Pinned prime-rl command shared by local and guarded adapters."""


def runner_command(plan, run, base_url, *, reply_limit=4096, dry=False):
    if not base_url.startswith("http://127.0.0.1:"):
        raise ValueError("Loopback only")
    model, rival, seed, blocks, workers = plan
    args = [
        "bash",
        "scripts/prime_rl_eval.sh",
        "environments/xmage_poc",
        "xmage-poc",
        "-m",
        model,
        "-n",
        str(4 * blocks),
        "-r",
        "1",
        "-c",
        str(workers),
        "--client.base-url",
        base_url,
        "--client.api-key-var",
        "XSE_LOOPBACK_KEY",
        "--client.skip-model-check",
        "--sampling.max-tokens",
        str(reply_limit),
        "--sampling.reasoning-effort",
        "none",
        "--env.taskset.num-games",
        str(4 * blocks),
        "--env.taskset.seed",
        str(seed),
        "--env.taskset.pilot-seat",
        "player_a",
        "--env.taskset.pilot-deck",
        "balanced",
        "--env.taskset.pilot-play-order",
        "balanced",
        "--env.opponent",
        "self_play" if rival else "scripted_v1",
        "--env.history-decisions",
        "1",
        "--env.auto-pass-priority",
        "true",
        "--env.auto-forced",
        "true",
        "--env.recording-mode",
        "benchmark",
        "--env.timeout.episode",
        "7200",
        "--env.output-dir",
        str(run / "games"),
        "--output-dir",
        str(run),
        "--run.name",
        "eval",
        "--no-dashboard",
    ]
    for role in ["pilot", "rival"] if rival else ["pilot"]:
        for k, v in [
            ("max-turns", "256"),
            ("max-input-tokens", "300000"),
            ("max-output-tokens", "80000"),
        ]:
            args.extend([f"--env.{role}.{k}", v])
    if rival:
        args.extend(["--env.rival.model", rival])
    return args + (["--dry-run"] if dry else [])
