"""What the agent has shown the model: evidence versions and duplicate-free tool output."""

from __future__ import annotations

from typing import Any


class EvidenceLog:
    """Every text the model saw for each source, kept separately and never replaced.

    Versions are not concatenated: a quote must appear word for word inside one of them.
    """

    def __init__(self, seed_discussions: list[dict[str, str]]) -> None:
        self.items: dict[str, dict[str, Any]] = {
            item["id"]: {**item, "versions": [item["text"]]} for item in seed_discussions
        }

    def record(self, source_id: str, url: str, title: str, text: str) -> None:
        item = self.items.get(source_id)
        if item is None:
            self.items[source_id] = {"id": source_id, "url": url, "title": title, "text": text, "versions": [text]}
        elif text not in item["versions"]:
            item["versions"].append(text)

    def has_shown(self, source_id: str, *parts: str) -> bool:
        """True if a single version already contains all of the parts."""
        versions = self.items.get(source_id, {}).get("versions", [])
        return any(all(part in version for part in parts) for version in versions)

    def _has_full_thread(self, source_id: str, thread: dict[str, Any]) -> bool:
        def contains_thread(version: str) -> bool:
            if thread["title"] not in version or thread["body"].strip() not in version:
                return False
            for author, association, body in thread["comments"]:
                # Seed discussions and thread reads label comments differently.
                headers = (f"Comment by {author}:\n", f"Comment by {author} ({association}):\n")
                if not any((header + body.strip()).strip() in version for header in headers):
                    return False
            return True

        return any(contains_thread(v) for v in self.items.get(source_id, {}).get("versions", []))

    def present(self, name: str, output: dict[str, Any], discovered: dict[str, dict[str, Any]]) -> dict[str, Any]:
        """Turn raw tool output into what the model is sent, recording any new source text."""
        if name == "inspect_repository":
            # URLs are dropped: findings can only cite discussion sources.
            return {
                "evidence_type": "repository metadata: not quotable, has no source_id",
                **output,
                "latest_releases": [{"tag": r["tag"], "published_at": r["published_at"]} for r in output["latest_releases"]],
                "recent_commits": [c["date"] for c in output["recent_commits"]],
            }
        if name == "search_issues":
            issues = []
            for issue in output["issues"]:
                source_id = f"issue-{issue['number']}"
                entry = {"number": issue["number"], "source_id": source_id, "title": issue["title"], "updated_at": issue["updated_at"]}
                if self.has_shown(source_id, issue["excerpt"].strip()):
                    entry["already_supplied"] = True
                else:
                    entry["excerpt"] = issue["excerpt"]
                    self.record(source_id, issue["url"], issue["title"], issue["excerpt"])
                issues.append(entry)
            return {"issues": issues, "total_matches": output["total_matches"]}

        source_id = output["source_id"]
        thread = discovered[source_id]["thread"]
        already_supplied = self.has_shown(source_id, output["text"]) or self._has_full_thread(source_id, thread)
        if not already_supplied:
            self.record(source_id, output["url"], output["title"], output["text"])
        self.items[source_id]["thread"] = thread  # author roles, for attribution in the summary
        if already_supplied:
            return {
                "source_id": source_id,
                "title": output["title"],
                "already_supplied": True,
                "comment_roles": [{"author": a, "association": role} for a, role, _ in thread["comments"]],
            }
        return {"source_id": source_id, "title": output["title"], "text": output["text"]}
