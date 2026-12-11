; ---- 10010010 ----
?_1841:
    push esi
    mov esi, dword [esp+8H]
    mov eax, dword [esi+10H]
    push eax
    call ?_2817
    add esp, 4
    test eax, eax
    jnz ?_1842
    mov eax, 1
    pop esi
    ret
