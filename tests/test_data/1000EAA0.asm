; ---- 1000EAA0 ----
?_1647:
    sub esp, 8
    push esi
    mov esi, dword [esp+10H]
    mov eax, dword [esi+10H]
    push eax
    push esi
    call ?_1389
    lea ecx, [esp+10H]
    mov dword [esi+10H], eax
    push eax
    lea edx, [esp+10H]
    push ecx
    lea eax, [esp+20H]
    push edx
    push eax
    call ?_2425
    add esp, 24
    test eax, eax
    jnz ?_1648
    push 1
    push ?_5314
    push 13325
    push ?_5260
    call ?_0267
    add esp, 16
    mov eax, 1
    pop esi
    add esp, 8
    ret
