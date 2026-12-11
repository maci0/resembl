; ---- 1000B4FA ----
?_1184:
    mov eax, dword [ebx+1H]
    xor esi, esi
    cmp eax, -1
    jz ?_1186
    push eax
    call ?_2817
    mov esi, eax
    add esp, 4
    test esi, esi
    jnz ?_1185
    pop esi
    pop ebp
    pop ebx
    pop ecx
    ret
?_1185: mov eax, dword [esi+4H]
    mov dword [esp+0CH], eax
?_1186: mov cl, byte [ebx]
    xor ebp, ebp
    mov eax, ?_5700
?_1187: cmp byte [eax], cl
    jz ?_1188
    add eax, 24
    inc ebp
    cmp eax, ?_5750
    jl ?_1187
    pop esi
    pop ebp
    xor eax, eax
    pop ebx
    pop ecx
    ret
