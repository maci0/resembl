; ---- 10007050 ----
?_0721:
    push ebx
    push esi
    mov esi, dword [esp+0CH]
    push edi
    mov eax, 2
    mov ecx, dword [esi+16B4H]
    cmp ecx, 13
    jle ?_0722
    mov edx, dword [esi+14H]
    shl eax, cl
    mov ecx, dword [esi+8H]
    or word [esi+16B0H], ax
    mov al, byte [esi+16B0H]
    mov byte [ecx+edx], al
    mov ecx, dword [esi+14H]
    mov edx, dword [esi+8H]
    inc ecx
    mov dword [esi+14H], ecx
    mov eax, ecx
    xor ecx, ecx
    mov cl, byte [esi+16B1H]
    mov byte [edx+eax], cl
    mov eax, dword [esi+14H]
    inc eax
    mov cx, 16
    mov dword [esi+14H], eax
    mov eax, dword [esi+16B4H]
    sub cx, ax
    mov edx, 2
    shr dx, cl
    add eax, -13
    mov dword [esi+16B4H], eax
    mov word [esi+16B0H], dx
    jmp ?_0723
?_0722: shl eax, cl
    or word [esi+16B0H], ax
    add ecx, 3
    mov dword [esi+16B4H], ecx
?_0723: mov ecx, dword [esi+16B4H]
    xor edx, edx
    mov dx, word [?_4899]
    mov eax, 16
    sub eax, edx
    cmp ecx, eax
    mov eax, dword [?_4898]
    jle ?_0724
    and eax, 0FFFFH
    mov edi, eax
    shl edi, cl
    mov ecx, dword [esi+8H]
    or word [esi+16B0H], di
    mov edi, dword [esi+14H]
    mov bl, byte [esi+16B0H]
    mov byte [ecx+edi], bl
    mov edi, dword [esi+14H]
    mov ebx, dword [esi+8H]
    xor ecx, ecx
    mov cl, byte [esi+16B1H]
    inc edi
    mov dword [esi+14H], edi
    mov byte [ebx+edi], cl
    mov ecx, dword [esi+14H]
    mov edi, dword [esi+16B4H]
    inc ecx
    mov dword [esi+14H], ecx
    mov cx, 16
    sub cx, di
    lea edx, [edi+edx-10H]
    shr ax, cl
    mov dword [esi+16B4H], edx
    mov word [esi+16B0H], ax
    jmp ?_0725
?_0724: shl eax, cl
    or word [esi+16B0H], ax
    add ecx, edx
    mov dword [esi+16B4H], ecx
?_0725: push esi
    call ?_0868
    mov ecx, dword [esi+16B4H]
    mov edx, dword [esi+16ACH]
    sub edx, ecx
    add esp, 4
    add edx, 11
    cmp edx, 9
    jge ?_0730
    cmp ecx, 13
    mov eax, 2
    jle ?_0726
    mov edx, dword [esi+14H]
    shl eax, cl
    mov ecx, dword [esi+8H]
    or word [esi+16B0H], ax
    mov al, byte [esi+16B0H]
    mov byte [ecx+edx], al
    mov ecx, dword [esi+14H]
    mov edx, dword [esi+8H]
    inc ecx
    mov dword [esi+14H], ecx
    mov eax, ecx
    xor ecx, ecx
    mov cl, byte [esi+16B1H]
    mov byte [edx+eax], cl
    mov eax, dword [esi+14H]
    inc eax
    mov cx, 16
    mov dword [esi+14H], eax
    mov eax, dword [esi+16B4H]
    sub cx, ax
    mov edx, 2
    shr dx, cl
    add eax, -13
    mov dword [esi+16B4H], eax
    mov word [esi+16B0H], dx
    jmp ?_0727
?_0726: shl eax, cl
    or word [esi+16B0H], ax
    add ecx, 3
    mov dword [esi+16B4H], ecx
?_0727: mov ecx, dword [esi+16B4H]
    xor edx, edx
    mov dx, word [?_4899]
    mov eax, 16
    sub eax, edx
    cmp ecx, eax
    mov eax, dword [?_4898]
    jle ?_0728
    and eax, 0FFFFH
    mov edi, eax
    shl edi, cl
    mov ecx, dword [esi+8H]
    or word [esi+16B0H], di
    mov edi, dword [esi+14H]
    mov bl, byte [esi+16B0H]
    mov byte [ecx+edi], bl
    mov edi, dword [esi+14H]
    mov ebx, dword [esi+8H]
    xor ecx, ecx
    mov cl, byte [esi+16B1H]
    inc edi
    mov dword [esi+14H], edi
    mov byte [ebx+edi], cl
    mov ecx, dword [esi+14H]
    mov edi, dword [esi+16B4H]
    inc ecx
    mov dword [esi+14H], ecx
    mov cx, 16
    sub cx, di
    lea edx, [edi+edx-10H]
    shr ax, cl
    mov dword [esi+16B4H], edx
    mov word [esi+16B0H], ax
    jmp ?_0729
?_0728: shl eax, cl
    or word [esi+16B0H], ax
    add ecx, edx
    mov dword [esi+16B4H], ecx
?_0729: push esi
    call ?_0868
    add esp, 4
?_0730: mov dword [esi+16ACH], 7
    pop edi
    pop esi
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
