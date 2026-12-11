; ---- 1001A110 ----
?_3025:
    call ?_3024
    fadd st0, st(0)
    fsub dword [?_4910]
    fcom dword [?_4921]
    fnstsw ax
    test ah, 01H
    jz ?_3026
    fld dword [?_4912]
    fmul st(0), st1
    fmulp st1, st(0)
    ret
