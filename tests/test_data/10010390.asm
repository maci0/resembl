; ---- 10010390 ----
?_1874:
    push esi
    push edi
    mov edi, dword [esp+0CH]
    mov eax, dword [edi+14H]
    push eax
    call ?_2817
    mov esi, eax
    add esp, 4
    test esi, esi
    jnz ?_1875
    pop edi
    or eax, 0FFFFFFFFH
    pop esi
    ret
