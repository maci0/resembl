; ---- 1001A255 ----
?_3036:
    push esi
    call ?_3420
    mov esi, eax
    test esi, esi
    jnz ?_3037
    pop esi
    ret
