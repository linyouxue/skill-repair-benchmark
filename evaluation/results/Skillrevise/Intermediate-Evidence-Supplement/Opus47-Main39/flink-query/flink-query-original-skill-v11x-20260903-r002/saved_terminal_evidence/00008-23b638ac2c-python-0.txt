try:
    import pypdf
    print('pypdf',pypdf.__version__)
except Exception as e:
    print('no pypdf',e)
