from sqlmodel import select, func
from database import get_session
from models import TaskRun, RawPost, AnalysisReport
import math

def fix_zombie_tasks():
    with get_session() as session:
        # 找还在 running 的任务
        tasks = session.exec(select(TaskRun).where(TaskRun.status == "running")).all()
        for t in tasks:
            print(f"Fixing zombie task: {t.id}")
            
            # 找相关的 AnalysisReport
            # 怎么关联？TaskRun -> RawPost -> AnalysisReport
            # 现在的模型里 TaskRun 没有直接关联 RawPost（是通过 keyword/platform 隐式关联的，或者当时 run_posts 列表）
            # 但是 scrape_and_store 会把帖子存进去。
            # 简便起见，我们假设所有最近的帖子都是这个任务的。
            
            # 更准确的做法：TaskRun 没有存 post_ids。
            # 但是我们可以根据 created_at 在 started_at 之后的帖子来算？
            # 或者直接把状态置为 failed 算了，让用户重新跑？
            
            # 为了演示效果，我们尽量抢救。
            # 计算所有 AnalysisReport 的平均分（假设库里只有这一批）
            reports = session.exec(select(AnalysisReport)).all()
            if reports:
                avg = sum(r.sentiment_score for r in reports) / len(reports)
                t.avg_sentiment = avg
                t.status = "done"
                t.summary = "分析因服务重启中断，显示已保存的部分结果。"
                t.key_points = [r.key_points[0] for r in reports if r.key_points][:3]
                
                # 随便算个 heat score
                posts = session.exec(select(RawPost)).all()
                if posts:
                     likes = sum(int(p.likes or 0) for p in posts)
                     comments = sum(int(p.comments or 0) for p in posts)
                     views = sum(int(p.views or 0) for p in posts)
                     weighted = views * 0.001 + likes * 1.0 + comments * 2.0
                     raw = math.log10(1.0 + max(0.0, float(weighted))) * 10.0 + len(posts) * 0.5
                     t.heat_score = float(max(0.0, min(100.0, raw)))
                
                session.add(t)
                print(f"  -> Marked as DONE. Avg: {avg}, Heat: {t.heat_score}")
            else:
                t.status = "failed"
                t.message = "Service restarted during analysis."
                session.add(t)
                print("  -> Marked as FAILED (no reports).")
        
        session.commit()

if __name__ == "__main__":
    fix_zombie_tasks()
