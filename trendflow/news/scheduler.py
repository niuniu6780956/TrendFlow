import asyncio
from datetime import timedelta
import json
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.events import EVENT_JOB_EXECUTED,EVENT_JOB_ERROR,EVENT_JOB_MISSED
from .models import utcnow


async def watch(collector,*,source_ids=None,interval_seconds=None,duration_seconds=None,limit=None,embed_backend=None):
    enabled=[source for source in collector.sources if source.enabled and (not source_ids or source.id in source_ids)]
    if not enabled:raise ValueError('No enabled sources selected')
    interval=interval_seconds or min(source.interval_seconds for source in enabled)
    if interval<1:raise ValueError('Scheduler interval must be at least 1 second')
    if duration_seconds is not None and duration_seconds<=0:raise ValueError('Watch duration must be positive')
    fired=0;active=set();summaries=[];stop=asyncio.Event()
    async def tick():
        nonlocal fired
        fired+=1;task=asyncio.current_task();active.add(task)
        try:
            result=await collector.scan(source_ids=source_ids,limit=limit,due_only=True,trigger='scheduler')
            if embed_backend and any(row['status'] in ('success','partial','not_modified') for row in result['reports']):
                from .semantic_service import update_embeddings
                import threading
                cancelled=threading.Event()
                embedding_task=asyncio.create_task(asyncio.to_thread(update_embeddings,collector.repo.path,backend=embed_backend,cancel_event=cancelled))
                try:
                    result['embeddings']=await asyncio.shield(embedding_task)
                except asyncio.CancelledError:
                    cancelled.set()
                    try:await embedding_task
                    except Exception:pass
                    raise
                except Exception as exc:
                    # News persistence survives resource pressure/model failures.
                    result['embeddings']={'status':'deferred_or_failed','error_type':type(exc).__name__,'no_silent_backend_fallback':True}
                    collector.log({'embedding_update_deferred':type(exc).__name__})
            summaries.append(result)
            if len(summaries)>50:del summaries[:-50]
            collector.log({'scheduler_tick':fired,'batch_id':result['batch_id'],'totals':result['totals']})
        finally:active.discard(task)
    def event(value):collector.log({'scheduler_event':value.code,'job_id':value.job_id,'error_type':type(value.exception).__name__ if getattr(value,'exception',None) else None})
    scheduler=AsyncIOScheduler(timezone='UTC')
    scheduler.add_listener(event,EVENT_JOB_EXECUTED|EVENT_JOB_ERROR|EVENT_JOB_MISSED)
    scheduler.add_job(tick,'interval',seconds=interval,id='news-collection',coalesce=True,max_instances=1,misfire_grace_time=60)
    scheduler.start();collector.log({'scheduler_started':True,'interval_seconds':interval,'source_ids':[source.id for source in enabled]})
    try:
        if duration_seconds is not None:await asyncio.sleep(duration_seconds)
        else:await stop.wait()
    finally:
        scheduler.pause()
        if active:await asyncio.gather(*list(active),return_exceptions=True)
        scheduler.shutdown(wait=True)
        collector.log({'scheduler_stopped':True,'ticks':fired})
    return {'interval_seconds':interval,'ticks':fired,'batches':summaries,'stopped':True}
