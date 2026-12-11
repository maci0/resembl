; ---- 100019C0 ----
?_0065:
    mov edx, dword [esp+4H]
    push ebx
    push esi
    xor esi, esi
    mov eax, dword [edx+24H]
    mov ecx, dword [edx+44H]
    shl eax, 1
    mov dword [edx+34H], eax
    mov eax, dword [edx+3CH]
    push edi
    mov word [eax+ecx*2-2H], si
    mov ecx, dword [edx+44H]
    mov edi, dword [edx+3CH]
    xor eax, eax
    lea ecx, [ecx+ecx-2H]
    mov ebx, ecx
    shr ecx, 2
    rep stosd
    mov ecx, ebx
    and ecx, 03H
    rep stosb
    mov eax, dword [edx+7CH]
    xor ecx, ecx
    pop edi
    lea eax, [eax+eax*2]
    shl eax, 2
    mov cx, word [?_4884+eax]
    mov dword [edx+78H], ecx
    xor ecx, ecx
    mov cx, word [?_4883+eax]
    mov dword [edx+84H], ecx
    xor ecx, ecx
    mov cx, word [?_4885+eax]
    mov dword [edx+88H], ecx
    xor ecx, ecx
    mov cx, word [?_4886+eax]
    mov dword [edx+64H], esi
    mov dword [edx+54H], esi
    mov dword [edx+6CH], esi
    mov eax, 2
    mov dword [edx+60H], esi
    mov dword [edx+40H], esi
    pop esi
    mov dword [edx+74H], ecx
    mov dword [edx+70H], eax
    mov dword [edx+58H], eax
    pop ebx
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
