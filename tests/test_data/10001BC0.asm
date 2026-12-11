; ---- 10001BC0 ----
?_0081:
    push ebx
    mov ebx, dword [esp+8H]
    push ebp
    push esi
    mov ebp, dword [ebx+24H]
    push edi
?_0082: mov eax, dword [ebx+64H]
    mov edx, dword [ebx+34H]
    mov ecx, dword [ebx+6CH]
    sub edx, eax
    sub edx, ecx
    jnz ?_0083
    test eax, eax
    jnz ?_0084
    test ecx, ecx
    jnz ?_0084
    mov edx, ebp
    jmp ?_0091
?_0083: cmp edx, -1
    jnz ?_0084
    mov edx, 4294967294
    jmp ?_0091
?_0084: mov ecx, dword [ebx+24H]
    lea ecx, [ecx+ebp-106H]
    cmp eax, ecx
    jc ?_0091
    mov edi, dword [ebx+30H]
    mov ecx, ebp
    mov eax, ecx
    lea esi, [edi+ebp]
    shr ecx, 2
    rep movsd
    mov ecx, eax
    and ecx, 03H
    rep movsb
    mov esi, dword [ebx+68H]
    mov ecx, dword [ebx+64H]
    mov eax, dword [ebx+54H]
    sub esi, ebp
    sub ecx, ebp
    mov dword [ebx+68H], esi
    mov esi, dword [ebx+44H]
    mov dword [ebx+64H], ecx
    mov ecx, dword [ebx+3CH]
    sub eax, ebp
    mov dword [ebx+54H], eax
    lea ecx, [ecx+esi*2]
?_0085: sub ecx, 2
    xor eax, eax
    mov ax, word [ecx]
    cmp eax, ebp
    jc ?_0086
    sub eax, ebp
    jmp ?_0087
?_0086: xor eax, eax
?_0087: dec esi
    mov word [ecx], ax
    jnz ?_0085
    mov eax, dword [ebx+38H]
    mov esi, ebp
    lea ecx, [eax+ebp*2]
?_0088: sub ecx, 2
    xor eax, eax
    mov ax, word [ecx]
    cmp eax, ebp
    jc ?_0089
    sub eax, ebp
    jmp ?_0090
?_0089: xor eax, eax
?_0090: dec esi
    mov word [ecx], ax
    jnz ?_0088
    add edx, ebp
?_0091: mov eax, dword [ebx]
    mov ecx, dword [eax+4H]
    test ecx, ecx
    jz ?_0093
    mov ecx, dword [ebx+6CH]
    mov esi, dword [ebx+64H]
    push edx
    mov edx, dword [ebx+30H]
    add ecx, esi
    add ecx, edx
    push ecx
    push eax
    call ?_0094
    mov ecx, dword [ebx+6CH]
    add esp, 12
    add ecx, eax
    mov esi, ecx
    mov dword [ebx+6CH], ecx
    cmp esi, 3
    jc ?_0092
    mov edx, dword [ebx+64H]
    mov eax, dword [ebx+30H]
    mov ecx, dword [ebx+50H]
    lea edi, [edx+eax]
    xor eax, eax
    mov al, byte [edi]
    mov dword [ebx+40H], eax
    shl eax, cl
    xor ecx, ecx
    mov cl, byte [edi+1H]
    xor eax, ecx
    mov ecx, dword [ebx+4CH]
    and eax, ecx
    mov dword [ebx+40H], eax
?_0092: cmp esi, 262
    jnc ?_0093
    mov edx, dword [ebx]
    mov eax, dword [edx+4H]
    test eax, eax
    jne ?_0082
?_0093: pop edi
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
    nop
    nop
    nop
