try:
    import pandas as pd
    print('pandas', pd.__version__)
except Exception as e:
    print('no pandas', e)
