; ---- 1000F3B0 ----
?_1731:
    push ebp
    push esi
    mov esi, dword [esp+0CH]
    push edi
    mov eax, dword [esi+10H]
    push eax
    push 1
    push 1
    call ?_2609
    mov ebp, eax
    add esp, 12
    test ebp, ebp
    jnz ?_1732
    push 1
    push ?_5320
    push 18802
    jmp ?_1733
?_1732: mov ecx, dword [esi+18H]
    push ecx
    call ?_2817
    mov edi, eax
    add esp, 4
    test edi, edi
    jnz ?_1734
    cmp dword [esi+18H], -1
    jz ?_1734
    push 1
    push ?_5319
    push 18816
?_1733: push ?_5260
    call ?_0267
    add esp, 16
    mov eax, 1
    pop edi
    pop esi
    pop ebp
    ret
