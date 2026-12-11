; ---- 1000E7D0 ----
?_1612:
    sub esp, 8
    push ebp
    mov ebp, dword [esp+10H]
    push esi
    mov eax, dword [ebp+10H]
    push eax
    push ebp
    call ?_1389
    mov esi, eax
    lea ecx, [esp+14H]
    push esi
    lea edx, [esp+14H]
    push ecx
    lea eax, [esp+24H]
    push edx
    push eax
    call ?_2425
    add esp, 24
    test eax, eax
    jnz ?_1613
    push 1
    push ?_5311
    push 12791
    push ?_5260
    call ?_0267
    add esp, 16
    mov eax, 1
    pop esi
    pop ebp
    add esp, 8
    ret
