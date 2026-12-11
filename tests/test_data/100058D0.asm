; ---- 100058D0 ----
?_0539:
    push ebx
    push ebp
    push esi
    mov esi, dword [esp+10H]
    test esi, esi
    push edi
    je ?_0565
    mov eax, dword [esi+1CH]
    test eax, eax
    je ?_0565
    cmp dword [esi], 0
    je ?_0565
    mov edx, dword [esp+18H]
    xor ebx, ebx
    cmp edx, 4
    mov edi, 4294967291
    setne bl
    dec ebx
    mov ebp, 5
    and ebx, 0FFFFFFFBH
    mov dword [esp+18H], ebx
?_0540: mov eax, dword [esi+1CH]
    mov ecx, dword [eax]
    cmp ecx, 13
    ja ?_0565
    jmp near [?_0569+ecx*4]
?_0541: mov ecx, dword [esi+4H]
    test ecx, ecx
    je ?_0556
    dec ecx
    xor edx, edx
    mov dword [esi+4H], ecx
    mov ecx, dword [esi+8H]
    inc ecx
    mov edi, ebx
    mov dword [esi+8H], ecx
    mov ecx, dword [esi]
    mov dl, byte [ecx]
    mov dword [eax+4H], edx
    mov eax, dword [esi+1CH]
    mov edx, dword [esi]
    mov ecx, dword [eax+4H]
    and ecx, 0FH
    inc edx
    cmp cl, 8
    mov dword [esi], edx
    jz ?_0542
    mov dword [eax], 13
    mov edx, dword [esi+1CH]
    mov dword [esi+18H], ?_5125
    mov dword [edx+4H], ebp
    jmp ?_0540
?_0542: mov ecx, dword [eax+4H]
    mov edx, dword [eax+10H]
    shr ecx, 4
    add ecx, 8
    cmp ecx, edx
    jbe ?_0543
    mov dword [eax], 13
    mov edx, dword [esi+1CH]
    mov dword [esi+18H], ?_5124
    mov dword [edx+4H], ebp
    jmp ?_0540
?_0543: mov dword [eax], 1
?_0544: mov eax, dword [esi+4H]
    test eax, eax
    je ?_0556
    dec eax
    xor ecx, ecx
    mov dword [esi+4H], eax
    mov eax, dword [esi+8H]
    inc eax
    mov edi, ebx
    mov ebx, dword [esi+1CH]
    mov dword [esi+8H], eax
    mov eax, dword [esi]
    xor edx, edx
    mov ebp, 31
    mov cl, byte [eax]
    inc eax
    mov dword [esi], eax
    mov eax, dword [ebx+4H]
    shl eax, 8
    add eax, ecx
    div ebp
    test edx, edx
    jz ?_0545
    mov dword [ebx], 13
    mov eax, dword [esi+1CH]
    mov ebx, dword [esp+18H]
    mov ebp, 5
    mov dword [esi+18H], ?_5123
    mov dword [eax+4H], ebp
    jmp ?_0540
?_0545: test cl, 20H
    jne ?_0554
    mov dword [ebx], 7
    mov ebx, dword [esp+18H]
    mov ebp, 5
    jmp ?_0540
?_0546: mov ecx, dword [eax+14H]
    push edi
    push esi
    push ecx
    call ?_0346
    mov edi, eax
    add esp, 12
    cmp edi, -3
    jnz ?_0547
    mov edx, dword [esi+1CH]
    mov dword [edx], 13
    mov eax, dword [esi+1CH]
    mov dword [eax+4H], 0
    jmp ?_0540
?_0547: test edi, edi
    jnz ?_0548
    mov edi, ebx
?_0548: cmp edi, 1
    jne ?_0556
    mov eax, dword [esi+1CH]
    mov edi, ebx
    mov edx, dword [eax+14H]
    lea ecx, [eax+4H]
    push ecx
    push esi
    push edx
    call ?_0336
    mov eax, dword [esi+1CH]
    add esp, 12
    mov ecx, dword [eax+0CH]
    test ecx, ecx
    jz ?_0549
    mov dword [eax], 12
    jmp ?_0540
?_0549: mov dword [eax], 8
?_0550: mov eax, dword [esi+4H]
    test eax, eax
    je ?_0556
    dec eax
    mov edx, dword [esi+1CH]
    mov dword [esi+4H], eax
    mov eax, dword [esi+8H]
    inc eax
    xor ecx, ecx
    mov dword [esi+8H], eax
    mov eax, dword [esi]
    mov edi, ebx
    mov cl, byte [eax]
    shl ecx, 24
    mov dword [edx+8H], ecx
    mov eax, dword [esi]
    inc eax
    mov dword [esi], eax
    mov eax, dword [esi+1CH]
    mov dword [eax], 9
?_0551: mov eax, dword [esi+4H]
    test eax, eax
    je ?_0556
    mov edx, dword [esi+8H]
    mov ecx, dword [esi]
    dec eax
    inc edx
    mov dword [esi+8H], edx
    mov dword [esi+4H], eax
    mov eax, dword [esi+1CH]
    xor edx, edx
    mov dl, byte [ecx]
    mov edi, ebx
    mov ecx, dword [eax+8H]
    shl edx, 16
    add ecx, edx
    mov dword [eax+8H], ecx
    mov eax, dword [esi]
    inc eax
    mov dword [esi], eax
    mov eax, dword [esi+1CH]
    mov dword [eax], 10
?_0552: mov eax, dword [esi+4H]
    test eax, eax
    je ?_0556
    mov edx, dword [esi+8H]
    mov ecx, dword [esi]
    dec eax
    inc edx
    mov dword [esi+8H], edx
    mov dword [esi+4H], eax
    mov eax, dword [esi+1CH]
    xor edx, edx
    mov dl, byte [ecx]
    mov edi, ebx
    mov ecx, dword [eax+8H]
    shl edx, 8
    add ecx, edx
    mov dword [eax+8H], ecx
    mov eax, dword [esi]
    inc eax
    mov dword [esi], eax
    mov eax, dword [esi+1CH]
    mov dword [eax], 11
?_0553: mov eax, dword [esi+4H]
    test eax, eax
    jz ?_0556
    mov edx, dword [esi+8H]
    mov ecx, dword [esi]
    dec eax
    inc edx
    mov dword [esi+4H], eax
    mov eax, dword [esi+1CH]
    mov dword [esi+8H], edx
    xor edx, edx
    mov dl, byte [ecx]
    mov ecx, dword [eax+8H]
    add ecx, edx
    mov edi, ebx
    mov dword [eax+8H], ecx
    mov eax, dword [esi]
    inc eax
    mov dword [esi], eax
    mov eax, dword [esi+1CH]
    mov ecx, dword [eax+4H]
    mov edx, dword [eax+8H]
    cmp ecx, edx
    je ?_0566
    mov dword [eax], 13
    mov edx, dword [esi+1CH]
    mov dword [esi+18H], ?_5122
    mov dword [edx+4H], ebp
    jmp ?_0540
?_0554: mov eax, dword [esi+1CH]
    mov ebx, dword [esp+18H]
    mov ebp, 5
    mov dword [eax], 2
?_0555: mov eax, dword [esi+4H]
    test eax, eax
    jnz ?_0557
?_0556: mov eax, edi
    pop edi
    pop esi
    pop ebp
    pop ebx
    ret
?_0557: mov edx, dword [esi+8H]
    mov ecx, dword [esi]
    dec eax
    inc edx
    mov dword [esi+8H], edx
    xor edx, edx
    mov dword [esi+4H], eax
    mov dl, byte [ecx]
    mov eax, dword [esi+1CH]
    mov edi, ebx
    shl edx, 24
    mov dword [eax+8H], edx
    mov eax, dword [esi]
    mov ecx, dword [esi+1CH]
    inc eax
    mov dword [esi], eax
    mov dword [ecx], 3
?_0558: mov eax, dword [esi+4H]
    test eax, eax
    jnz ?_0559
    mov eax, edi
    pop edi
    pop esi
    pop ebp
    pop ebx
    ret
?_0559: mov edx, dword [esi]
    dec eax
    mov dword [esi+4H], eax
    mov eax, dword [esi+8H]
    inc eax
    xor ecx, ecx
    mov dword [esi+8H], eax
    mov eax, dword [esi+1CH]
    mov cl, byte [edx]
    mov edi, ebx
    mov edx, dword [eax+8H]
    shl ecx, 16
    add edx, ecx
    mov dword [eax+8H], edx
    mov eax, dword [esi]
    mov edx, dword [esi+1CH]
    inc eax
    mov dword [esi], eax
    mov dword [edx], 4
?_0560: mov eax, dword [esi+4H]
    test eax, eax
    jnz ?_0561
    mov eax, edi
    pop edi
    pop esi
    pop ebp
    pop ebx
    ret
?_0561: mov ecx, dword [esi]
    dec eax
    mov dword [esi+4H], eax
    mov eax, dword [esi+8H]
    inc eax
    xor edx, edx
    mov dword [esi+8H], eax
    mov eax, dword [esi+1CH]
    mov dl, byte [ecx]
    mov edi, ebx
    mov ecx, dword [eax+8H]
    shl edx, 8
    add ecx, edx
    mov dword [eax+8H], ecx
    mov eax, dword [esi]
    inc eax
    mov dword [esi], eax
    mov eax, dword [esi+1CH]
    mov dword [eax], ebp
?_0562: mov eax, dword [esi+4H]
    test eax, eax
    jnz ?_0563
    mov eax, edi
    pop edi
    pop esi
    pop ebp
    pop ebx
    ret
?_0563: mov edx, dword [esi+8H]
    mov ecx, dword [esi]
    dec eax
    inc edx
    mov dword [esi+4H], eax
    mov eax, dword [esi+1CH]
    mov dword [esi+8H], edx
    xor edx, edx
    mov dl, byte [ecx]
    mov ecx, dword [eax+8H]
    add ecx, edx
    pop edi
    mov dword [eax+8H], ecx
    mov eax, dword [esi]
    inc eax
    mov dword [esi], eax
    mov eax, dword [esi+1CH]
    mov ecx, dword [eax+8H]
    mov dword [esi+30H], ecx
    pop esi
    mov dword [eax], 6
    pop ebp
    mov eax, 2
    pop ebx
    ret
?_0564: mov edx, dword [esi+1CH]
    mov dword [edx], 13
    mov eax, dword [esi+1CH]
    mov dword [esi+18H], ?_5121
    mov dword [eax+4H], 0
?_0565: pop edi
    pop esi
    pop ebp
    mov eax, 4294967294
    pop ebx
    ret
?_0566: mov ecx, dword [esi+1CH]
    mov dword [ecx], 12
?_0567: pop edi
    pop esi
    pop ebp
    mov eax, 1
    pop ebx
    ret
