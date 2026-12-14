try:
    import pyscipopt
    print('pyscipopt', pyscipopt.__version__)
except Exception as e:
    print('NO_PYSCIPOPT', type(e).__name__, e)
