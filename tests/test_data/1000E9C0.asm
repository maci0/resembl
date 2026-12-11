; ---- 1000E9C0 ----
?_1638:
    push edi
    mov edi, dword [esp+8H]
    mov eax, dword [edi+10H]
    push eax
    push edi
    call ?_1389
    lea ecx, [esp+10H]
    push eax
    push ecx
    push 0
    push 0
    mov dword [edi+10H], eax
    call ?_2425
    add esp, 24
    test eax, eax
    jnz ?_1639
    push 1
    push ?_5313
    push 13231
    push ?_5260
    call ?_0267
    add esp, 16
    mov eax, 1
    pop edi
    ret
