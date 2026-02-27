def get_issue_context(issue):    
    return {
        "title": issue.title,                               # tytuł issue          
        "body": issue.body,                                 # pobiera treść z issue
        "author": issue.user.login,                         # autor 
        "labels": [label.name for label in issue.labels],   # labele
        "state": issue.state,                               # status
    }