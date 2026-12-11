; ---- 1000E8D0 ----
?_1625:
    sub esp, 8
    push ebp
    mov ebp, dword [esp+10H]
    mov eax, dword [ebp+10H]
    push eax
    push ebp
    call ?_1389
    lea ecx, [esp+10H]
    mov dword [ebp+10H], eax
    push eax
    lea edx, [esp+10H]
    push ecx
    lea eax, [esp+20H]
    push edx
    push eax
    call ?_2425
    add esp, 24
    test eax, eax
    jnz ?_1626
    push 1
    push ?_5312
    push 13037
    push ?_5260
    call ?_0267
    add esp, 16
    mov eax, 1
    pop ebp
    add esp, 8
    ret
