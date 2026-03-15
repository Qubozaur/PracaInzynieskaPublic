def create_branch_with_changes(repo, branch_name, code_changes, issue_number):
    try:
        default_branch = repo.default_branch
        source = repo.get_branch(default_branch)
        base_sha = source.commit.sha

        try:
            repo.create_git_ref(ref=f"refs/heads/{branch_name}", sha=base_sha)
            print(f"[INFO] Created branch: {branch_name}")
        except Exception:
            print(f"[INFO] Branch {branch_name} already exists — updating")

        for change in code_changes:
            file_path = change["path"]
            new_content = change["content"]

            try:
                existing = repo.get_contents(file_path, ref=branch_name)
                repo.update_file(
                    path=file_path,
                    message=f"fix: apply LLM suggestion for issue #{issue_number}",
                    content=new_content,
                    sha=existing.sha,
                    branch=branch_name,
                )
            except Exception:
                repo.create_file(
                    path=file_path,
                    message=f"fix: create file suggested for issue #{issue_number}",
                    content=new_content,
                    branch=branch_name,
                )

        return True

    except Exception as e:
        print(f"[ERROR] Failed to create branch with changes: {e}")
        return False