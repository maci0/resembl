; ---- 1000C336 ----
?_1299:
    mov eax, dword [esp+18H]
    push 255
    push 0
    push 6
    mov ecx, dword [eax+5DH]
    push 2
    push ecx
    call ?_2482
    add esp, 20
    test eax, eax
    jz ?_1300
    mov edx, dword [ebx+8H]
    add eax, 20
    push edx
    push eax
    call ?_2502
    add esp, 8
?_1300: mov dword [edi+esi*8+0CH], 0
    mov dword [edi+esi*8+10H], 0
    pop edi
    pop esi
    mov eax, 1
    pop ebx
    ret
    nop
    nop
?_1301: push esi
    mov esi, dword [esp+8H]
    push edi
    mov edi, dword [esp+10H]
    xor eax, eax
    mov edx, dword [esi+8H]
    lea ecx, [edi+0CH]
?_1302: cmp dword [ecx], edx
    jz ?_1303
    inc eax
    add ecx, 8
    cmp eax, 6
    jl ?_1302
    pop edi
    pop esi
    xor eax, eax
    ret
