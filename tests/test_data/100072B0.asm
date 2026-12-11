; ---- 100072B0 ----
?_0731:
    push ebx
    push ebp
    mov ebp, dword [esp+14H]
    push esi
    mov esi, dword [esp+10H]
    xor eax, eax
    push edi
    mov ecx, dword [esi+7CH]
    test ecx, ecx
    jle ?_0733
    cmp byte [esi+1CH], 2
    jnz ?_0732
    push esi
    call ?_0861
    add esp, 4
?_0732: lea eax, [esi+0B10H]
    push eax
    push esi
    call ?_0744
    lea ecx, [esi+0B1CH]
    push ecx
    push esi
    call ?_0744
    push esi
    call ?_0788
    mov edx, dword [esi+16A0H]
    mov ecx, dword [esi+16A4H]
    add edx, 10
    add ecx, 10
    shr edx, 3
    shr ecx, 3
    add esp, 20
    cmp ecx, edx
    ja ?_0735
    jmp ?_0734
?_0733: lea ecx, [ebp+5H]
?_0734: mov edx, ecx
?_0735: lea edi, [ebp+4H]
    cmp edi, edx
    ja ?_0736
    mov ebx, dword [esp+18H]
    test ebx, ebx
    jz ?_0736
    mov edi, dword [esp+20H]
    push edi
    push ebp
    push ebx
    push esi
    call ?_0718
    add esp, 16
    jmp ?_0742
?_0736: cmp ecx, edx
    mov ecx, dword [esi+16B4H]
    jne ?_0739
    mov edi, dword [esp+20H]
    cmp ecx, 13
    lea eax, [edi+2H]
    jle ?_0737
    mov edx, eax
    shl edx, cl
    mov ecx, dword [esi+8H]
    or word [esi+16B0H], dx
    mov edx, dword [esi+14H]
    mov bl, byte [esi+16B0H]
    mov byte [ecx+edx], bl
    mov edx, dword [esi+14H]
    mov ebx, dword [esi+8H]
    inc edx
    mov dword [esi+14H], edx
    mov ecx, edx
    xor edx, edx
    mov dl, byte [esi+16B1H]
    mov byte [ebx+ecx], dl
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
    jmp ?_0738
?_0737: shl eax, cl
    or word [esi+16B0H], ax
    add ecx, 3
    mov dword [esi+16B4H], ecx
?_0738: push ?_4900
    push ?_4897
    push esi
    call ?_0843
    add esp, 12
    jmp ?_0742
?_0739: mov edi, dword [esp+20H]
    cmp ecx, 13
    lea edx, [edi+4H]
    jle ?_0740
    mov ebx, edx
    mov ebp, dword [esi+8H]
    shl ebx, cl
    or word [esi+16B0H], bx
    mov ebx, dword [esi+14H]
    mov cl, byte [esi+16B0H]
    mov byte [ebx+ebp], cl
    mov ebx, dword [esi+14H]
    mov ebp, dword [esi+8H]
    inc ebx
    mov dword [esi+14H], ebx
    mov ecx, ebx
    xor ebx, ebx
    mov bl, byte [esi+16B1H]
    mov byte [ecx+ebp], bl
    mov ecx, dword [esi+14H]
    mov ebx, dword [esi+16B4H]
    inc ecx
    mov dword [esi+14H], ecx
    mov cx, 16
    sub cx, bx
    shr dx, cl
    add ebx, -13
    mov dword [esi+16B4H], ebx
    mov word [esi+16B0H], dx
    jmp ?_0741
?_0740: shl edx, cl
    or word [esi+16B0H], dx
    add ecx, 3
    mov dword [esi+16B4H], ecx
?_0741: mov ecx, dword [esi+0B14H]
    inc eax
    push eax
    mov eax, dword [esi+0B20H]
    inc eax
    inc ecx
    push eax
    push ecx
    push esi
    call ?_0804
    lea edx, [esi+980H]
    lea eax, [esi+8CH]
    push edx
    push eax
    push esi
    call ?_0843
    add esp, 28
?_0742: push esi
    call ?_0714
    add esp, 4
    test edi, edi
    jz ?_0743
    push esi
    call ?_0871
    add esp, 4
?_0743: pop edi
    pop esi
    pop ebp
    pop ebx
    ret
    nop
    nop
