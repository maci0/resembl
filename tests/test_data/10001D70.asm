; ---- 10001D70 ----
?_0098:
    push ecx
    push ebp
    push esi
    mov esi, dword [esp+10H]
    push edi
    xor edi, edi
?_0099: mov eax, dword [esi+6CH]
    cmp eax, 262
    jnc ?_0101
    push esi
    call ?_0081
    mov eax, dword [esi+6CH]
    add esp, 4
    cmp eax, 262
    jnc ?_0100
    mov ecx, dword [esp+18H]
    test ecx, ecx
    je ?_0117
?_0100: test eax, eax
    je ?_0113
?_0101: cmp eax, 3
    jc ?_0102
    mov eax, dword [esi+40H]
    mov ecx, dword [esi+50H]
    mov edx, dword [esi+64H]
    mov edi, dword [esi+30H]
    shl eax, cl
    xor ecx, ecx
    mov cl, byte [edi+edx+2H]
    mov edi, dword [esi+4CH]
    xor eax, ecx
    mov ecx, dword [esi+3CH]
    and eax, edi
    xor edi, edi
    mov dword [esi+40H], eax
    mov di, word [ecx+eax*2]
    mov eax, dword [esi+2CH]
    mov ecx, dword [esi+38H]
    and eax, edx
    mov word [ecx+eax*2], di
    mov edx, dword [esi+40H]
    mov eax, dword [esi+3CH]
    mov cx, word [esi+64H]
    mov word [eax+edx*2], cx
?_0102: test edi, edi
    jz ?_0103
    mov edx, dword [esi+64H]
    mov eax, dword [esi+24H]
    sub edx, edi
    sub eax, 262
    cmp edx, eax
    ja ?_0103
    cmp dword [esi+80H], 2
    jz ?_0103
    push edi
    push esi
    call ?_0118
    add esp, 8
    mov dword [esi+58H], eax
?_0103: mov eax, dword [esi+58H]
    cmp eax, 3
    jc ?_0108
    mov edx, dword [esi+1698H]
    mov ebp, dword [esi+169CH]
    mov cl, al
    mov ax, word [esi+64H]
    sub ax, word [esi+68H]
    sub cl, 3
    mov byte [esp+14H], cl
    mov word [ebp+edx*2], ax
    mov edx, dword [esi+1690H]
    mov ebp, dword [esi+1698H]
    add eax, 65535
    mov byte [edx+ebp], cl
    mov edx, dword [esi+1698H]
    mov ecx, dword [esp+14H]
    inc edx
    mov dword [esi+1698H], edx
    and ecx, 0FFH
    xor edx, edx
    mov dl, byte [?_4903+ecx]
    inc word [esi+edx*4+490H]
    cmp ax, 256
    lea ecx, [esi+edx*4+490H]
    jnc ?_0104
    and eax, 0FFFFH
    xor ecx, ecx
    mov cl, byte [?_4901+eax]
    mov eax, ecx
    jmp ?_0105
?_0104: and eax, 0FFFFH
    shr eax, 7
    xor edx, edx
    mov dl, byte [?_4902+eax]
    mov eax, edx
?_0105: inc word [esi+eax*4+980H]
    mov eax, dword [esi+1694H]
    mov edx, dword [esi+1698H]
    dec eax
    xor ecx, ecx
    cmp edx, eax
    mov eax, dword [esi+58H]
    mov edx, dword [esi+78H]
    sete cl
    mov ebp, ecx
    mov ecx, dword [esi+6CH]
    sub ecx, eax
    cmp eax, edx
    mov dword [esi+6CH], ecx
    ja ?_0107
    cmp ecx, 3
    jc ?_0107
    dec eax
    mov dword [esi+58H], eax
?_0106: mov edx, dword [esi+64H]
    mov eax, dword [esi+30H]
    mov edi, dword [esi+40H]
    inc edx
    xor ecx, ecx
    mov dword [esi+64H], edx
    mov cl, byte [edx+eax+2H]
    mov eax, ecx
    mov ecx, dword [esi+50H]
    shl edi, cl
    mov ecx, dword [esi+3CH]
    xor eax, edi
    mov edi, dword [esi+4CH]
    and eax, edi
    xor edi, edi
    mov dword [esi+40H], eax
    mov di, word [ecx+eax*2]
    mov ecx, dword [esi+2CH]
    mov eax, dword [esi+38H]
    and edx, ecx
    mov word [eax+edx*2], di
    mov ecx, dword [esi+40H]
    mov edx, dword [esi+3CH]
    mov ax, word [esi+64H]
    mov word [edx+ecx*2], ax
    mov eax, dword [esi+58H]
    dec eax
    mov dword [esi+58H], eax
    jnz ?_0106
    jmp ?_0109
?_0107: mov ecx, dword [esi+64H]
    mov edx, dword [esi+30H]
    add ecx, eax
    xor eax, eax
    add edx, ecx
    mov dword [esi+64H], ecx
    mov ecx, dword [esi+50H]
    mov dword [esi+58H], 0
    mov al, byte [edx]
    mov dword [esi+40H], eax
    shl eax, cl
    xor ecx, ecx
    mov cl, byte [edx+1H]
    xor eax, ecx
    mov ecx, dword [esi+4CH]
    and eax, ecx
    mov dword [esi+40H], eax
    jmp ?_0110
?_0108: mov edx, dword [esi+64H]
    mov eax, dword [esi+30H]
    mov ecx, dword [esi+1698H]
    mov al, byte [edx+eax]
    mov edx, dword [esi+169CH]
    mov byte [esp+0CH], al
    mov word [edx+ecx*2], 0
    mov ecx, dword [esi+1690H]
    mov edx, dword [esi+1698H]
    mov byte [ecx+edx], al
    mov eax, dword [esp+0CH]
    mov ebp, dword [esi+1698H]
    and eax, 0FFH
    inc ebp
    xor edx, edx
    lea eax, [esi+eax*4+8CH]
    mov dword [esi+1698H], ebp
    inc word [eax]
    mov ecx, dword [esi+1694H]
    mov ebp, dword [esi+1698H]
    dec ecx
    cmp ebp, ecx
    mov ecx, dword [esi+6CH]
    sete dl
    dec ecx
    mov ebp, edx
    mov dword [esi+6CH], ecx
?_0109: inc dword [esi+64H]
?_0110: test ebp, ebp
    je ?_0099
    mov ecx, dword [esi+54H]
    test ecx, ecx
    jl ?_0111
    mov edx, dword [esi+30H]
    mov eax, ecx
    add eax, edx
    jmp ?_0112
?_0111: xor eax, eax
?_0112: mov edx, dword [esi+64H]
    push 0
    sub edx, ecx
    push edx
    push eax
    push esi
    call ?_0731
    mov ecx, dword [esi]
    mov eax, dword [esi+64H]
    push ecx
    mov dword [esi+54H], eax
    call ?_0055
    mov edx, dword [esi]
    add esp, 20
    mov eax, dword [edx+10H]
    test eax, eax
    jz ?_0117
    jmp ?_0099
?_0113: mov ecx, dword [esi+54H]
    test ecx, ecx
    jl ?_0114
    mov eax, dword [esi+30H]
    add eax, ecx
    jmp ?_0115
?_0114: xor eax, eax
?_0115: mov ebp, dword [esp+18H]
    xor edx, edx
    cmp ebp, 4
    sete dl
    push edx
    mov edx, dword [esi+64H]
    sub edx, ecx
    push edx
    push eax
    push esi
    call ?_0731
    mov ecx, dword [esi]
    mov eax, dword [esi+64H]
    push ecx
    mov dword [esi+54H], eax
    call ?_0055
    mov edx, dword [esi]
    add esp, 20
    mov eax, dword [edx+10H]
    test eax, eax
    jnz ?_0116
    mov esi, ebp
    xor eax, eax
    cmp esi, 4
    pop edi
    setne al
    dec eax
    pop esi
    and eax, 02H
    pop ebp
    pop ecx
    ret
?_0116: mov eax, dword [esp+18H]
    pop edi
    sub eax, 4
    pop esi
    neg eax
    sbb eax, eax
    pop ebp
    and al, 0FFFFFFFEH
    add eax, 3
    pop ecx
    ret
