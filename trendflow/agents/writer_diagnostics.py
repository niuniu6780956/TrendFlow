"""Read-only explanation of the existing strict writer equality rule."""
from difflib import SequenceMatcher


def writer_diff(output):
    segments=output['deliverables']['script.json']['segments']
    original='\n'.join(s['text'] for s in segments)
    expected=original.strip();observed=output['deliverables']['narration.md'].strip()
    mismatch=next((i for i,(a,b) in enumerate(zip(expected,observed)) if a!=b),min(len(expected),len(observed)))
    if expected==observed:return {'passed':True,'rule':'newline_join_segments_then_strip_equals_narration_strip'}
    offset=mismatch+(len(original)-len(original.lstrip()));start=0;paragraph=None
    for segment in segments:
        if offset<=start+len(segment['text']):paragraph=segment['id'];break
        start+=len(segment['text'])+1
    return {'passed':False,'code':'NARRATION_SCRIPT_MISMATCH','rule':'newline_join_segments_then_strip_equals_narration_strip',
        'segment_id':paragraph,'first_difference_index':mismatch,
        'json_text':original,'markdown_text':output['deliverables']['narration.md'],
        'expected_character':expected[mismatch:mismatch+1] or '<EOF>',
        'observed_character':observed[mismatch:mismatch+1] or '<EOF>',
        'expected_context':expected[max(0,mismatch-20):mismatch+21],
        'observed_context':observed[max(0,mismatch-20):mismatch+21],
        'operations':[{'operation':tag,'expected_range':[a,b],'observed_range':[c,d]}
                      for tag,a,b,c,d in SequenceMatcher(None,expected,observed,autojunk=False).get_opcodes() if tag!='equal'],
        'paragraph_order_changed':len(segments)>1 and observed=='\n'.join(s['text'] for s in reversed(segments)).strip()}
