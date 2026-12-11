; ---- 10002210 ----
?_0129:
    push ecx
    push ebx
    push ebp
    push esi
    mov esi, dword [esp+14H]
    push edi
    xor edi, edi
    mov ebp, 2
?_0130: mov eax, dword [esi+6CH]
    cmp eax, 262
    jnc ?_0132
    push esi
    call ?_0081
    mov eax, dword [esi+6CH]
    mov ebx, dword [esp+20H]
    add esp, 4
    cmp eax, 262
    jnc ?_0131
    test ebx, ebx
    je ?_0153
?_0131: test eax, eax
    je ?_0148
?_0132: cmp eax, 3
    jc ?_0133
    mov eax, dword [esi+40H]
    mov ecx, dword [esi+50H]
    mov edx, dword [esi+64H]
    mov edi, dword [esi+4CH]
    shl eax, cl
    mov ecx, dword [esi+30H]
    xor ebx, ebx
    mov bl, byte [ecx+edx+2H]
    mov ecx, dword [esi+3CH]
    xor eax, ebx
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
?_0133: mov edx, dword [esi+58H]
    mov eax, dword [esi+68H]
    test edi, edi
    mov dword [esi+70H], edx
    mov dword [esi+5CH], eax
    mov dword [esi+58H], ebp
    jz ?_0136
    mov eax, dword [esi+78H]
    mov ecx, edx
    cmp ecx, eax
    jnc ?_0136
    mov edx, dword [esi+64H]
    mov eax, dword [esi+24H]
    sub edx, edi
    sub eax, 262
    cmp edx, eax
    ja ?_0136
    cmp dword [esi+80H], ebp
    jz ?_0134
    push edi
    push esi
    call ?_0118
    add esp, 8
    mov dword [esi+58H], eax
?_0134: mov eax, dword [esi+58H]
    cmp eax, 5
    ja ?_0136
    cmp dword [esi+80H], 1
    jz ?_0135
    cmp eax, 3
    jnz ?_0136
    mov ecx, dword [esi+64H]
    mov edx, dword [esi+68H]
    sub ecx, edx
    cmp ecx, 4096
    jbe ?_0136
?_0135: mov dword [esi+58H], ebp
?_0136: mov eax, dword [esi+70H]
    cmp eax, 3
    jc ?_0143
    cmp dword [esi+58H], eax
    ja ?_0143
    mov edx, dword [esi+64H]
    mov eax, dword [esi+6CH]
    mov cl, byte [esi+70H]
    mov ebx, dword [esi+169CH]
    lea ebp, [edx+eax-3H]
    mov ax, dx
    sub ax, word [esi+5CH]
    mov edx, dword [esi+1698H]
    sub cl, 3
    dec eax
    mov byte [esp+18H], cl
    mov word [ebx+edx*2], ax
    mov edx, dword [esi+1690H]
    mov ebx, dword [esi+1698H]
    add eax, 65535
    mov byte [edx+ebx], cl
    mov edx, dword [esi+1698H]
    mov ecx, dword [esp+18H]
    inc edx
    mov dword [esi+1698H], edx
    and ecx, 0FFH
    xor edx, edx
    mov dl, byte [?_4903+ecx]
    inc word [esi+edx*4+490H]
    cmp ax, 256
    lea ecx, [esi+edx*4+490H]
    jnc ?_0137
    and eax, 0FFFFH
    xor ecx, ecx
    mov cl, byte [?_4901+eax]
    mov eax, ecx
    jmp ?_0138
?_0137: and eax, 0FFFFH
    shr eax, 7
    xor edx, edx
    mov dl, byte [?_4902+eax]
    mov eax, edx
?_0138: inc word [esi+eax*4+980H]
    mov eax, dword [esi+1694H]
    mov ecx, dword [esi+1698H]
    mov edx, dword [esi+6CH]
    dec eax
    xor ebx, ebx
    cmp ecx, eax
    mov eax, dword [esi+70H]
    mov ecx, 1
    sete bl
    sub ecx, eax
    add edx, ecx
    add eax, -2
    mov dword [esi+6CH], edx
    mov dword [esi+70H], eax
?_0139: mov ecx, dword [esi+64H]
    inc ecx
    mov edx, ecx
    mov dword [esi+64H], ecx
    cmp edx, ebp
    ja ?_0140
    mov eax, dword [esi+40H]
    mov ecx, dword [esi+50H]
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
?_0140: mov eax, dword [esi+70H]
    dec eax
    mov dword [esi+70H], eax
    jnz ?_0139
    mov ecx, dword [esi+64H]
    mov ebp, 2
    inc ecx
    mov dword [esi+60H], 0
    test ebx, ebx
    mov dword [esi+58H], ebp
    mov dword [esi+64H], ecx
    je ?_0130
    mov edx, dword [esi+54H]
    test edx, edx
    jl ?_0141
    mov eax, dword [esi+30H]
    add eax, edx
    jmp ?_0142
?_0141: xor eax, eax
?_0142: sub ecx, edx
    push 0
    push ecx
    push eax
    push esi
    call ?_0731
    mov eax, dword [esi]
    mov edx, dword [esi+64H]
    push eax
    mov dword [esi+54H], edx
    call ?_0055
    mov ecx, dword [esi]
    add esp, 20
    mov eax, dword [ecx+10H]
    test eax, eax
    je ?_0153
    jmp ?_0130
?_0143: mov eax, dword [esi+60H]
    test eax, eax
    je ?_0147
    mov edx, dword [esi+64H]
    mov eax, dword [esi+30H]
    mov ecx, dword [esi+1698H]
    mov al, byte [edx+eax-1H]
    mov edx, dword [esi+169CH]
    mov byte [esp+10H], al
    mov word [edx+ecx*2], 0
    mov ecx, dword [esi+1690H]
    mov edx, dword [esi+1698H]
    mov byte [ecx+edx], al
    mov eax, dword [esp+10H]
    mov edx, dword [esi+1698H]
    and eax, 0FFH
    inc edx
    lea eax, [esi+eax*4+8CH]
    mov dword [esi+1698H], edx
    inc word [eax]
    mov ecx, dword [esi+1694H]
    mov eax, dword [esi+1698H]
    dec ecx
    cmp eax, ecx
    jnz ?_0146
    mov ecx, dword [esi+54H]
    test ecx, ecx
    jl ?_0144
    mov edx, dword [esi+30H]
    mov eax, ecx
    add eax, edx
    jmp ?_0145
?_0144: xor eax, eax
?_0145: mov edx, dword [esi+64H]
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
    add esp, 20
?_0146: mov edx, dword [esi+64H]
    mov ecx, dword [esi+6CH]
    inc edx
    dec ecx
    mov dword [esi+64H], edx
    mov edx, dword [esi]
    mov dword [esi+6CH], ecx
    mov eax, dword [edx+10H]
    test eax, eax
    je ?_0153
    jmp ?_0130
?_0147: mov ecx, dword [esi+64H]
    mov eax, dword [esi+6CH]
    inc ecx
    dec eax
    mov dword [esi+60H], 1
    mov dword [esi+64H], ecx
    mov dword [esi+6CH], eax
    jmp ?_0130
?_0148: mov eax, dword [esi+60H]
    test eax, eax
    jz ?_0149
    mov eax, dword [esi+64H]
    mov ecx, dword [esi+30H]
    mov edx, dword [esi+1698H]
    mov al, byte [eax+ecx-1H]
    mov ecx, dword [esi+169CH]
    mov byte [esp+1CH], al
    mov word [ecx+edx*2], 0
    mov edx, dword [esi+1690H]
    mov ecx, dword [esi+1698H]
    mov byte [edx+ecx], al
    mov eax, dword [esi+1698H]
    mov edx, dword [esp+1CH]
    inc eax
    and edx, 0FFH
    mov dword [esi+1698H], eax
    inc word [esi+edx*4+8CH]
    mov dword [esi+60H], 0
    lea eax, [esi+edx*4+8CH]
?_0149: mov ecx, dword [esi+54H]
    test ecx, ecx
    jl ?_0150
    mov eax, dword [esi+30H]
    add eax, ecx
    jmp ?_0151
?_0150: xor eax, eax
?_0151: xor edx, edx
    cmp ebx, 4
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
    jnz ?_0152
    xor eax, eax
    cmp ebx, 4
    setne al
    dec eax
    pop edi
    and eax, ebp
    pop esi
    pop ebp
    pop ebx
    pop ecx
    ret
?_0152: mov eax, ebx
    pop edi
    sub eax, 4
    pop esi
    neg eax
    sbb eax, eax
    pop ebp
    and al, 0FFFFFFFEH
    pop ebx
    add eax, 3
    pop ecx
    ret
