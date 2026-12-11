; ---- 10023812 ----
?_4880:
    push esi
    mov esi, dword [esp+8H]
    test esi, esi
    jz ?_4881
    push esi
    call ?_3393
    inc eax
    push eax
    call ?_3109
    pop ecx
    test eax, eax
    pop ecx
    jz ?_4881
    push esi
    push eax
    call ?_4074
    pop ecx
    pop ecx
    pop esi
    ret
