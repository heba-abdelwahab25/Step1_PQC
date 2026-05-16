import re
import sys

def main():
    with open("observer/app/main.py", "r") as f:
        content = f.read()

    # 1. 1024: db.session.add(insight); db.session.commit()
    content = re.sub(
        r'db\.session\.add\(insight\)\s+db\.session\.commit\(\)',
        r'safe_db_execute(lambda: db.session.add(insight))',
        content
    )
    
    # 2. 1063: db.session.add(rule); try: db.session.commit()
    content = re.sub(
        r'db\.session\.add\(rule\)\s+try:\s+db\.session\.commit\(\)\s+except Exception:\s+db\.session\.rollback\(\)',
        r'try:\n        safe_db_execute(lambda: db.session.add(rule))\n    except Exception:\n        pass',
        content
    )
    
    # 3. 1146, 1268, 342, 3149, etc: db.session.add(something); db.session.commit()
    content = re.sub(
        r'db\.session\.add\((.*?)\)\s+db\.session\.commit\(\)',
        r'safe_db_execute(lambda: db.session.add(\1))',
        content
    )

    content = re.sub(
        r'db\.session\.merge\((.*?)\)\s+db\.session\.commit\(\)',
        r'safe_db_execute(lambda: db.session.merge(\1))',
        content
    )

    content = re.sub(
        r'try:\s+db\.session\.commit\(\)\s+except Exception:\s+db\.session\.rollback\(\)',
        r'try:\n        safe_db_execute(lambda: None)\n    except Exception:\n        pass',
        content
    )

    # Any remaining commits in main.py are just replaced by safe_db_execute(lambda: None) or we can just replace them
    content = re.sub(r'(\s+)db\.session\.commit\(\)', r'\1safe_db_execute(lambda: None)', content)
    
    with open("observer/app/main.py", "w") as f:
        f.write(content)

    print("Replaced main.py")

    with open("observer/app/__init__.py", "r") as f:
        init_c = f.read()
    
    init_c = re.sub(
        r'db\.session\.add\(user\)\s+db\.session\.commit\(\)',
        r'safe_db_execute(lambda: db.session.add(user))',
        init_c
    )
    # Be careful not to replace the db.session.commit() inside safe_db_execute itself!
    # safe_db_execute is in __init__.py. The only other commit is at the end.
    
    with open("observer/app/__init__.py", "w") as f:
        f.write(init_c)

if __name__ == "__main__":
    main()
