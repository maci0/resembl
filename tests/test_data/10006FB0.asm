; ---- 10006FB0 ----
?_0718:
    mov eax, dword [esp+4H]
    mov ecx, dword [eax+16B4H]
    cmp ecx, 13
    jle ?_0719
    mov edx, dword [esp+10H]
    push ebx
    push esi
    mov esi, edx
    shl esi, cl
    mov ecx, dword [eax+8H]
    push edi
    or word [eax+16B0H], si
    mov esi, dword [eax+14H]
    mov bl, byte [eax+16B0H]
    mov byte [ecx+esi], bl
    mov esi, dword [eax+14H]
    mov edi, dword [eax+8H]
    xor ecx, ecx
    mov cl, byte [eax+16B1H]
    inc esi
    mov dword [eax+14H], esi
    mov byte [edi+esi], cl
    mov ecx, dword [eax+14H]
    mov esi, dword [eax+16B4H]
    inc ecx
    mov dword [eax+14H], ecx
    mov cx, 16
    sub cx, si
    pop edi
    shr dx, cl
    add esi, -13
    mov dword [eax+16B4H], esi
    pop esi
    pop ebx
    mov word [eax+16B0H], dx
    jmp ?_0720
?_0719: mov edx, dword [esp+10H]
    shl edx, cl
    or word [eax+16B0H], dx
    add ecx, 3
    mov dword [eax+16B4H], ecx
?_0720: mov ecx, dword [esp+0CH]
    mov edx, dword [esp+8H]
    push 1
    push ecx
    push edx
    push eax
    call ?_0874
    add esp, 16
    ret
    nop
    nop
    nop
