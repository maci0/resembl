; ---- 1000C29E ----
?_1295:
    mov eax, dword [esp+14H]
    push 255
    push 0
    push 6
    mov ecx, dword [eax+5DH]
    push 2
    push ecx
    call ?_2482
    mov ecx, dword [esp+20H]
    mov edx, dword [?_5380]
    add esp, 20
    mov dword [ecx+14H], edx
    mov edx, dword [ecx+8H]
    mov dword [edi+esi*8+0CH], edx
    mov edx, dword [ecx+10H]
    test eax, eax
    mov dword [edi+esi*8+10H], edx
    jz ?_1296
    mov ecx, dword [ecx+8H]
    mov edx, dword [eax+2H]
    push 2
    push ecx
    push edx
    call ?_2564
    add esp, 12
?_1296: xor eax, eax
    mov al, byte [?_5532]
    push eax
    call ?_2440
    add esp, 4
    mov eax, 1
    pop edi
    pop esi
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
?_1297: push ebx
    mov ebx, dword [esp+8H]
    push esi
    push edi
    mov edi, dword [esp+14H]
    mov ecx, dword [ebx+8H]
    xor esi, esi
    lea eax, [edi+0CH]
?_1298: cmp dword [eax], ecx
    jz ?_1299
    inc esi
    add eax, 8
    cmp esi, 6
    jl ?_1298
    pop edi
    pop esi
    xor eax, eax
    pop ebx
    ret
