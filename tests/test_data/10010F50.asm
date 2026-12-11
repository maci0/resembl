; ---- 10010F50 ----
?_1966:
    push esi
    mov esi, dword [esp+8H]
    test esi, esi
    jz ?_1969
    mov eax, dword [esi+1CH]
    test eax, eax
    jz ?_1967
    push eax
    call ?_0663
    add esp, 4
    mov dword [esi+1CH], 0
?_1967: mov eax, dword [esi+20H]
    test eax, eax
    jz ?_1968
    push eax
    call ?_0663
    add esp, 4
    mov dword [esi+20H], 0
?_1968: push esi
    call ?_0663
    add esp, 4
?_1969: pop esi
    ret
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
