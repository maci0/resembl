; ---- 1000B3F2 ----
?_1174:
    cmp dword [?_5701+edx], -1
    jne ?_1170
    cmp byte [?_5704+edx], 3
    jne ?_1170
    cmp dword [?_5703+edx], 4
    jge ?_1170
    mov byte [ebp+168H], cl
    mov eax, dword [?_5703+edx]
    inc eax
    pop edi
    pop esi
    mov dword [?_5703+edx], eax
    pop ebp
    mov eax, 1
    pop ebx
    add esp, 24
    ret
    nop
    nop
    nop
    nop
    nop
    nop
    nop
?_1175: push esi
    mov esi, dword [esp+8H]
    cmp byte [esi+6H], -1
    jz ?_1182
    mov dl, byte [esi]
    xor ecx, ecx
    mov eax, ?_5700
?_1176: cmp byte [eax], dl
    jz ?_1177
    add eax, 24
    inc ecx
    cmp eax, ?_5750
    jl ?_1176
    pop esi
    xor eax, eax
    ret
?_1177: cmp ecx, 42
    jl ?_1178
    pop esi
    xor eax, eax
    ret
?_1178: lea eax, [ecx+ecx*2]
    shl eax, 3
    cmp byte [?_5704+eax], 1
    jz ?_1179
    pop esi
    xor eax, eax
    ret
?_1179: cmp dword [?_5705+eax], -1
    jz ?_1180
    pop esi
    xor eax, eax
    ret
?_1180: mov eax, dword [esi+7H]
    cmp eax, -1
    jz ?_1181
    push eax
    call ?_2817
    add esp, 4
    test eax, eax
    jnz ?_1181
    pop esi
    ret
?_1181: mov eax, dword [esi+1H]
    cmp eax, -1
    jz ?_1182
    push eax
    call ?_2817
    add esp, 4
    test eax, eax
    jnz ?_1182
    pop esi
    ret
