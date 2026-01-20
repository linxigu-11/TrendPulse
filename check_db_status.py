from sqlmodel import select
from database import get_session
from models import TaskRun, RawPost, AnalysisReport

def debug_check():
    with get_session() as session:
        print("=== TaskRuns ===")
        tasks = session.exec(select(TaskRun)).all()
        for t in tasks:
            print(f"Task {t.id}: status={t.status}, selected={t.selected_count}, analyzed={t.analyzed_count}")
        
        print("\n=== RawPosts (limit 5) ===")
        posts = session.exec(select(RawPost).limit(5)).all()
        for p in posts:
            print(f"Post {p.id}: task_run_id={p.task_run_id}, is_analyzed={p.is_analyzed}")
            
        print("\n=== AnalysisReports (limit 5) ===")
        reports = session.exec(select(AnalysisReport).limit(5)).all()
        for r in reports:
            print(f"Report {r.id}: raw_post_id={r.raw_post_id}, score={r.sentiment_score}")
            print(f"  Summary: {r.summary[:50]}...")
            print(f"  Key Points: {r.key_points}")

if __name__ == "__main__":
    debug_check()
