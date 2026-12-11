; ---- 10019BE0 ----
?_2968:
    push esi
    mov esi, dword [esp+8H]
    cmp si, 768
    jc ?_2969
    or eax, 0FFFFFFFFH
    pop esi
    ret
