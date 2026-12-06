"""Same application factory for the CLI and a future local workbench."""
def open_production(config,*,resume=False,creative_memory=None,allow_paid=False,allow_tts=False,allow_media=False,authorizer=None):
    if config.import_manifest or config.entry_stage!='topic' or config.duration>config.chapter_seconds:
        from .chapters import ChapterProductionApp
        return ChapterProductionApp(config,resume=resume,creative_memory=creative_memory)
    from .app import ProductionApp
    return ProductionApp(config,resume=resume,creative_memory=creative_memory,allow_paid=allow_paid,allow_tts=allow_tts,allow_media=allow_media,authorizer=authorizer)
