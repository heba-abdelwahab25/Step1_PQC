import re

def main():
    with open("observer/app/main.py", "r") as f:
        content = f.read()

    # Revert safe_db_execute(lambda: db.session.add(row)) back to db.session.add(row)
    content = re.sub(
        r'safe_db_execute\(lambda:\s*(db\.session\.add\(.*?\))\)',
        r'\1',
        content
    )
    
    # Revert safe_db_execute(lambda: db.session.merge(row)) back to db.session.merge(row)
    content = re.sub(
        r'safe_db_execute\(lambda:\s*(db\.session\.merge\(.*?\))\)',
        r'\1',
        content
    )

    # Revert safe_db_execute(lambda: None) back to pass
    content = re.sub(
        r'safe_db_execute\(lambda:\s*None\)',
        r'pass',
        content
    )

    with open("observer/app/main.py", "w") as f:
        f.write(content)

    print("Reverted lambda wrappers in main.py")

    with open("observer/app/__init__.py", "r") as f:
        init_c = f.read()
    
    # init.py only had safe_db_execute(lambda: db.session.add(user)) at the end, which is NOT double wrapped.
    # So we leave that one, because there is no outer safe_db_execute for it!
    # Wait, the prompt says "Replace with safe wrapper". So the one in __init__.py is CORRECT.
    
    print("Checked __init__.py")

if __name__ == "__main__":
    main()
