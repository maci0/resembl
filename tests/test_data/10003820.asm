; ---- 10003820 ----
?_0287:
    push esi
    mov esi, dword [esp+8H]
    mov eax, dword [esi+3CH]
    test eax, eax
    jz ?_0288
    or eax, 0FFFFFFFFH
    pop esi
    ret
