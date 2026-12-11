; ---- 10007BD0 ----
?_0804:
    push ebx
    push ebp
    mov eax, dword [esp+10H]
    push esi
    mov esi, dword [esp+10H]
    push edi
    mov ecx, dword [esi+16B4H]
    cmp ecx, 11
    jle ?_0805
    add eax, -257
    mov edx, eax
    shl edx, cl
    mov ecx, dword [esi+14H]
    or word [esi+16B0H], dx
    mov edx, dword [esi+8H]
    mov bl, byte [esi+16B0H]
    mov byte [ecx+edx], bl
    mov ecx, dword [esi+14H]
    mov edi, dword [esi+8H]
    xor edx, edx
    mov dl, byte [esi+16B1H]
    inc ecx
    mov dword [esi+14H], ecx
    mov byte [ecx+edi], dl
    mov edx, dword [esi+16B4H]
    mov ebp, dword [esi+14H]
    mov cx, 16
    sub cx, dx
    inc ebp
    shr ax, cl
    add edx, -11
    mov dword [esi+14H], ebp
    mov dword [esi+16B4H], edx
    mov word [esi+16B0H], ax
    jmp ?_0806
?_0805: add eax, -257
    shl eax, cl
    or word [esi+16B0H], ax
    add ecx, 5
    mov dword [esi+16B4H], ecx
?_0806: mov ecx, dword [esi+16B4H]
    cmp ecx, 11
    jle ?_0807
    mov edx, dword [esp+1CH]
    lea eax, [edx-1H]
    mov edx, eax
    shl edx, cl
    mov ecx, dword [esi+14H]
    or word [esi+16B0H], dx
    mov edx, dword [esi+8H]
    mov bl, byte [esi+16B0H]
    mov byte [ecx+edx], bl
    mov ecx, dword [esi+14H]
    mov edi, dword [esi+8H]
    xor edx, edx
    mov dl, byte [esi+16B1H]
    inc ecx
    mov dword [esi+14H], ecx
    mov byte [ecx+edi], dl
    mov edx, dword [esi+16B4H]
    mov ebp, dword [esi+14H]
    mov cx, 16
    sub cx, dx
    inc ebp
    shr ax, cl
    add edx, -11
    mov dword [esi+14H], ebp
    mov dword [esi+16B4H], edx
    mov word [esi+16B0H], ax
    jmp ?_0808
?_0807: mov eax, dword [esp+1CH]
    dec eax
    shl eax, cl
    or word [esi+16B0H], ax
    add ecx, 5
    mov dword [esi+16B4H], ecx
?_0808: mov ecx, dword [esi+16B4H]
    mov ebp, dword [esp+20H]
    cmp ecx, 12
    lea eax, [ebp-4H]
    jle ?_0809
    mov edx, eax
    shl edx, cl
    mov ecx, dword [esi+14H]
    or word [esi+16B0H], dx
    mov edx, dword [esi+8H]
    mov bl, byte [esi+16B0H]
    mov byte [ecx+edx], bl
    mov edx, dword [esi+14H]
    mov edi, dword [esi+8H]
    inc edx
    mov dword [esi+14H], edx
    mov ecx, edx
    xor edx, edx
    mov dl, byte [esi+16B1H]
    mov byte [ecx+edi], dl
    mov ecx, dword [esi+14H]
    mov edx, dword [esi+16B4H]
    inc ecx
    mov dword [esi+14H], ecx
    mov cx, 16
    sub cx, dx
    shr ax, cl
    add edx, -12
    mov dword [esi+16B4H], edx
    mov word [esi+16B0H], ax
    jmp ?_0810
?_0809: shl eax, cl
    or word [esi+16B0H], ax
    add ecx, 4
    mov dword [esi+16B4H], ecx
?_0810: xor edi, edi
    test ebp, ebp
    jle ?_0814
?_0811: mov ecx, dword [esi+16B4H]
    cmp ecx, 13
    jle ?_0812
    xor edx, edx
    xor eax, eax
    mov dl, byte [?_4896+edi]
    mov ax, word [esi+edx*4+0A76H]
    mov edx, eax
    shl edx, cl
    mov ecx, dword [esi+14H]
    or word [esi+16B0H], dx
    mov edx, dword [esi+8H]
    mov bl, byte [esi+16B0H]
    mov byte [ecx+edx], bl
    mov edx, dword [esi+14H]
    mov ebx, dword [esi+8H]
    inc edx
    mov dword [esi+14H], edx
    mov ecx, edx
    xor edx, edx
    mov dl, byte [esi+16B1H]
    mov byte [ecx+ebx], dl
    mov ecx, dword [esi+14H]
    mov edx, dword [esi+16B4H]
    inc ecx
    mov dword [esi+14H], ecx
    mov cx, 16
    sub cx, dx
    shr ax, cl
    add edx, -13
    mov dword [esi+16B4H], edx
    mov word [esi+16B0H], ax
    jmp ?_0813
?_0812: xor eax, eax
    mov al, byte [?_4896+edi]
    mov dx, word [esi+eax*4+0A76H]
    shl dx, cl
    or word [esi+16B0H], dx
    add ecx, 3
    mov dword [esi+16B4H], ecx
?_0813: inc edi
    cmp edi, ebp
    jl ?_0811
?_0814: mov eax, dword [esp+18H]
    lea ecx, [esi+8CH]
    dec eax
    push eax
    push ecx
    push esi
    call ?_0815
    mov edx, dword [esp+28H]
    lea eax, [esi+980H]
    dec edx
    push edx
    push eax
    push esi
    call ?_0815
    add esp, 24
    pop edi
    pop esi
    pop ebp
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
