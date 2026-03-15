def create_branch_with_changes(repo, branch_name, code_changes, issue_number):          # tworzy nowy branch z zmienionym kodem
    try:
        default_branch = repo.default_branch                                            # wybiera domyślny branch z repozytorium
        source = repo.get_branch(default_branch)                                        # przyporządkowuje source do domyślnego brancha
        base_sha = source.commit.sha                                                    # klucz sha potrzebny do tworzenia nowych branchy 

        try:
            repo.create_git_ref(ref=f"refs/heads/{branch_name}", sha=base_sha)          # tworzy nowy branch o danej nazwie z wcześniej pobranym kluczem 
            print(f"[INFO] Created branch: {branch_name}")                              # logowanie w cloud 
        except Exception:   
            print(f"[INFO] Branch {branch_name} already exists — updating")             # logowanie w cloud jeśli taki branch już istnieje

        for change in code_changes:                                                     # iteruje po zmianach 
            file_path = change["path"]                                                  # ścieżka do zmian 
            new_content = change["content"]                                             # jakie nowe zmiany 
            try:
                existing = repo.get_contents(file_path, ref=branch_name)                # pobiera aktualny stan repo z domyślnym branchem 
                repo.update_file(                                                       # update pliku w repo o nową ścieżkę, wiadomość, zawartość i nazwę brancha
                    path=file_path,
                    message=f"fix: apply LLM suggestion for issue #{issue_number}",
                    content=new_content,
                    sha=existing.sha,
                    branch=branch_name,
                )
            except Exception:
                repo.create_file(                                                       # tworzy nowy plik jeśli go nie ma 
                    path=file_path,                                                     # update repo o plik z nową ścieżką, zawartością i nazwą brancha
                    message=f"fix: create file suggested for issue #{issue_number}",
                    content=new_content,
                    branch=branch_name,
                )
        return True

    except Exception as e:                                                              # obsługa błędów
        print(f"[ERROR] Failed to create branch with changes: {e}")
        return False