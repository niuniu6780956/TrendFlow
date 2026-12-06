"""Deterministic illustration, not a speed benchmark or a production model call."""
from functools import lru_cache
import json


@lru_cache(maxsize=8)
def square(number):
    return number * number


def run():
    square.cache_clear()
    first=square(3);after_first=square.cache_info()._asdict()
    second=square(3);after_second=square.cache_info()._asdict()
    assert first==second==9
    assert after_first['hits']==0 and after_first['misses']==1
    assert after_second['hits']==1 and after_second['misses']==1
    return {'inputs':[3,3],'outputs':[first,second],'after_first':after_first,'after_second':after_second,
        'method':'actual local Python stdlib execution','speedup_measured':False,'model_calls':0}


if __name__=='__main__':print(json.dumps(run(),ensure_ascii=False,indent=2))
