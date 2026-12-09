import fcntl
import importlib
import shutil
import tempfile

campaign = importlib.import_module("campaign_aihubmix_r021")
with (campaign.AUDIT / "campaign.lock").open("a") as lock:
    fcntl.flock(lock, fcntl.LOCK_EX)
    assert not (campaign.AUDIT / "selection.json").exists()
    campaign.verify_environments()
    training = campaign.ROOT / "training"
    source = training / "skilltta-adapter-r019"
    evidence = source / "method_evidence"
    candidate = training / "round-1-skill"
    with tempfile.TemporaryDirectory(dir=training) as tmp:
        from pathlib import Path
        staged = Path(tmp) / "skill"
        shutil.copytree(training / "inputs/original_skills", staged)
        guide = staged / "skilltta-task-guidance"
        guide.mkdir()
        synthesis = campaign.read(evidence / "synthesis.json")
        (guide / "SKILL.md").write_text(synthesis["skill_markdown"].rstrip() + "\n")
        repair = campaign.read(evidence / "repair_round_1.json")
        assert campaign.apply_updates(staged, repair["updates"]) == repair["applied_updates"]
        assert campaign.file_map(staged) == campaign.file_map(source / "working_skills")
        if candidate.exists():
            assert campaign.file_map(candidate) == campaign.file_map(staged)
        else:
            staged.rename(candidate)
    progress_path = campaign.AUDIT / "progress.json"
    progress = campaign.read(progress_path) if progress_path.exists() else {}
    raise SystemExit(campaign.measure("select-round-1", "train", candidate, progress) is None)

