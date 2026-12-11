; ---- 10005DB0 ----
?_0575:
    sub esp, 256
    mov ecx, dword [esp+104H]
    push ebx
    push ebp
    push esi
    mov esi, dword [esp+114H]
    push edi
    xor edi, edi
    mov edx, esi
    mov dword [esp+54H], edi
    mov dword [esp+58H], edi
    mov dword [esp+5CH], edi
    mov dword [esp+60H], edi
    mov dword [esp+64H], edi
    mov dword [esp+68H], edi
    mov dword [esp+6CH], edi
    mov dword [esp+70H], edi
    mov dword [esp+74H], edi
    mov dword [esp+78H], edi
    mov dword [esp+7CH], edi
    mov dword [esp+80H], edi
    mov dword [esp+84H], edi
    mov dword [esp+88H], edi
    mov dword [esp+8CH], edi
    mov dword [esp+90H], edi
?_0576: mov eax, dword [ecx]
    add ecx, 4
    mov ebp, dword [esp+eax*4+54H]
    lea eax, [esp+eax*4+54H]
    inc ebp
    dec edx
    mov dword [eax], ebp
    jnz ?_0576
    cmp dword [esp+54H], esi
    jnz ?_0578
    mov ecx, dword [esp+128H]
    mov edx, dword [esp+12CH]
    mov dword [ecx], edi
    mov dword [edx], edi
?_0577: pop edi
    pop esi
    pop ebp
    xor eax, eax
    pop ebx
    add esp, 256
    ret
