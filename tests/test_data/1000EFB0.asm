; ---- 1000EFB0 ----
?_1699:
    mov edx, dword [esp+4H]
    cmp byte [edx+10H], 1
    jnz ?_1700
    xor ecx, ecx
    mov cl, byte [edx+3H]
    mov eax, ecx
    shl eax, 4
    add eax, ecx
    shl eax, 8
    add eax, ecx
    shl eax, 4
    add eax, ecx
    lea eax, [eax+eax*8]
    or dword [?_5761+eax*4], 20H
?_1700: cmp byte [edx+10H], 14
    jnz ?_1701
    xor ecx, ecx
    mov cl, byte [edx+3H]
    mov eax, ecx
    shl eax, 4
    add eax, ecx
    shl eax, 8
    add eax, ecx
    shl eax, 4
    add eax, ecx
    lea eax, [eax+eax*8]
    or dword [?_5761+eax*4], 40H
?_1701: cmp byte [edx+10H], 18
    jnz ?_1703
    mov edx, dword [edx+11H]
    cmp edx, 4
    jl ?_1702
    mov edx, 4
?_1702: mov eax, dword [?_4924+edx*4]
    mov dword [?_5257], edx
    mov dword [?_5256], eax
?_1703: xor eax, eax
    ret
    nop
    nop
    nop
    nop
    nop
    nop
