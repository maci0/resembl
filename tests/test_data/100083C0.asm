; ---- 100083C0 ----
?_0843:
    mov eax, dword [esp+4H]
    sub esp, 8
    xor ecx, ecx
    mov edx, dword [eax+1698H]
    push ebx
    push ebp
    mov ebp, dword [esp+18H]
    push esi
    push edi
    test edx, edx
    je ?_0858
?_0844: mov edx, dword [eax+169CH]
    xor edi, edi
    xor ebx, ebx
    mov di, word [edx+ecx*2]
    mov edx, dword [eax+1690H]
    mov bl, byte [ecx+edx]
    inc ecx
    test edi, edi
    mov edx, ebx
    mov dword [esp+14H], ecx
    jne ?_0846
    mov di, word [ebp+edx*4+2H]
    mov ecx, dword [eax+16B4H]
    mov esi, 16
    sub esi, edi
    cmp ecx, esi
    jle ?_0845
    xor esi, esi
    mov si, word [ebp+edx*4]
    mov edx, esi
    shl edx, cl
    mov ecx, dword [eax+8H]
    or word [eax+16B0H], dx
    mov edx, dword [eax+14H]
    mov bl, byte [eax+16B0H]
    mov byte [ecx+edx], bl
    mov edx, dword [eax+14H]
    mov ebx, dword [eax+8H]
    inc edx
    mov dword [eax+14H], edx
    mov ecx, edx
    xor edx, edx
    mov dl, byte [eax+16B1H]
    mov byte [ecx+ebx], dl
    mov ecx, dword [eax+14H]
    mov edx, dword [eax+16B4H]
    inc ecx
    mov dword [eax+14H], ecx
    mov cx, 16
    sub cx, dx
    shr si, cl
    lea ecx, [edx+edi-10H]
    mov word [eax+16B0H], si
    jmp ?_0856
?_0845: mov dx, word [ebp+edx*4]
    shl dx, cl
    or word [eax+16B0H], dx
    add ecx, edi
    jmp ?_0856
?_0846: xor ebx, ebx
    mov ecx, dword [eax+16B4H]
    mov bl, byte [?_4903+edx]
    xor esi, esi
    mov dword [esp+1CH], ebx
    mov si, word [ebp+ebx*4+406H]
    mov ebp, 16
    sub ebp, esi
    mov dword [esp+10H], esi
    cmp ecx, ebp
    jle ?_0847
    mov ebp, dword [esp+20H]
    xor esi, esi
    mov si, word [ebp+ebx*4+404H]
    mov ebp, dword [eax+8H]
    mov ebx, esi
    shl ebx, cl
    or word [eax+16B0H], bx
    mov ebx, dword [eax+14H]
    mov cl, byte [eax+16B0H]
    mov byte [ebx+ebp], cl
    mov ebx, dword [eax+14H]
    inc ebx
    xor ecx, ecx
    mov cl, byte [eax+16B1H]
    mov dword [eax+14H], ebx
    mov ebp, ebx
    mov ebx, dword [eax+8H]
    mov byte [ebx+ebp], cl
    mov ecx, dword [eax+14H]
    mov ebx, dword [eax+16B4H]
    inc ecx
    mov dword [eax+14H], ecx
    mov cx, 16
    sub cx, bx
    shr si, cl
    mov ecx, dword [esp+10H]
    lea ecx, [ebx+ecx-10H]
    mov ebx, dword [esp+1CH]
    mov word [eax+16B0H], si
    mov dword [eax+16B4H], ecx
    jmp ?_0848
?_0847: mov ebp, dword [esp+20H]
    mov bp, word [ebp+ebx*4+404H]
    shl bp, cl
    mov ecx, dword [eax+16B4H]
    or word [eax+16B0H], bp
    add ecx, esi
    mov dword [eax+16B4H], ecx
?_0848: mov esi, dword [?_4893+ebx*4]
    test esi, esi
    je ?_0850
    mov ecx, dword [?_4904+ebx*4]
    mov ebx, 16
    sub edx, ecx
    mov ecx, dword [eax+16B4H]
    sub ebx, esi
    cmp ecx, ebx
    jle ?_0849
    mov ebx, edx
    mov ebp, dword [eax+8H]
    shl ebx, cl
    or word [eax+16B0H], bx
    mov ebx, dword [eax+14H]
    mov cl, byte [eax+16B0H]
    mov byte [ebx+ebp], cl
    mov ebx, dword [eax+14H]
    inc ebx
    xor ecx, ecx
    mov cl, byte [eax+16B1H]
    mov dword [eax+14H], ebx
    mov ebp, ebx
    mov ebx, dword [eax+8H]
    mov byte [ebx+ebp], cl
    mov ecx, dword [eax+14H]
    mov ebx, dword [eax+16B4H]
    inc ecx
    mov dword [eax+14H], ecx
    mov cx, 16
    sub cx, bx
    shr dx, cl
    mov word [eax+16B0H], dx
    lea edx, [ebx+esi-10H]
    mov dword [eax+16B4H], edx
    jmp ?_0850
?_0849: shl edx, cl
    or word [eax+16B0H], dx
    add ecx, esi
    mov dword [eax+16B4H], ecx
?_0850: dec edi
    cmp edi, 256
    jnc ?_0851
    xor ebx, ebx
    mov bl, byte [?_4901+edi]
    jmp ?_0852
?_0851: mov ecx, edi
    shr ecx, 7
    xor ebx, ebx
    mov bl, byte [?_4902+ecx]
?_0852: mov ebp, dword [esp+24H]
    mov ecx, dword [eax+16B4H]
    xor esi, esi
    mov edx, 16
    mov si, word [ebp+ebx*4+2H]
    mov dword [esp+1CH], ebx
    sub edx, esi
    cmp ecx, edx
    jle ?_0853
    xor edx, edx
    mov dx, word [ebp+ebx*4]
    mov ebp, dword [eax+8H]
    mov ebx, edx
    shl ebx, cl
    or word [eax+16B0H], bx
    mov ebx, dword [eax+14H]
    mov cl, byte [eax+16B0H]
    mov byte [ebx+ebp], cl
    mov ebx, dword [eax+14H]
    inc ebx
    xor ecx, ecx
    mov cl, byte [eax+16B1H]
    mov dword [eax+14H], ebx
    mov ebp, ebx
    mov ebx, dword [eax+8H]
    mov byte [ebx+ebp], cl
    mov ecx, dword [eax+14H]
    mov ebx, dword [eax+16B4H]
    inc ecx
    mov dword [eax+14H], ecx
    mov cx, 16
    sub cx, bx
    mov ebp, dword [esp+20H]
    shr dx, cl
    mov word [eax+16B0H], dx
    lea edx, [ebx+esi-10H]
    mov ebx, dword [esp+1CH]
    mov dword [eax+16B4H], edx
    jmp ?_0854
?_0853: mov dx, word [ebp+ebx*4]
    mov ebp, dword [esp+20H]
    shl dx, cl
    or word [eax+16B0H], dx
    add ecx, esi
    mov dword [eax+16B4H], ecx
?_0854: mov edx, dword [?_4894+ebx*4]
    test edx, edx
    je ?_0857
    mov ecx, dword [?_4905+ebx*4]
    mov esi, 16
    sub edi, ecx
    mov ecx, dword [eax+16B4H]
    sub esi, edx
    cmp ecx, esi
    jle ?_0855
    mov esi, edi
    shl esi, cl
    mov ecx, dword [eax+8H]
    or word [eax+16B0H], si
    mov esi, dword [eax+14H]
    mov bl, byte [eax+16B0H]
    mov byte [ecx+esi], bl
    mov esi, dword [eax+14H]
    mov ebx, dword [eax+8H]
    xor ecx, ecx
    mov cl, byte [eax+16B1H]
    inc esi
    mov dword [eax+14H], esi
    mov byte [esi+ebx], cl
    mov ecx, dword [eax+14H]
    mov esi, dword [eax+16B4H]
    inc ecx
    mov dword [eax+14H], ecx
    mov cx, 16
    sub cx, si
    lea edx, [esi+edx-10H]
    shr di, cl
    mov dword [eax+16B4H], edx
    mov word [eax+16B0H], di
    jmp ?_0857
?_0855: shl edi, cl
    or word [eax+16B0H], di
    add ecx, edx
?_0856: mov dword [eax+16B4H], ecx
?_0857: mov ecx, dword [esp+14H]
    mov edx, dword [eax+1698H]
    cmp ecx, edx
    jc ?_0844
?_0858: mov ecx, dword [eax+16B4H]
    xor esi, esi
    mov si, word [ebp+402H]
    mov edx, 16
    sub edx, esi
    cmp ecx, edx
    jle ?_0859
    xor edx, edx
    mov dx, word [ebp+400H]
    mov edi, edx
    shl edi, cl
    mov ecx, dword [eax+8H]
    or word [eax+16B0H], di
    mov edi, dword [eax+14H]
    mov bl, byte [eax+16B0H]
    mov byte [ecx+edi], bl
    mov edi, dword [eax+14H]
    mov ebx, dword [eax+8H]
    xor ecx, ecx
    mov cl, byte [eax+16B1H]
    inc edi
    mov dword [eax+14H], edi
    mov byte [edi+ebx], cl
    mov ecx, dword [eax+14H]
    mov edi, dword [eax+16B4H]
    inc ecx
    mov dword [eax+14H], ecx
    mov cx, 16
    sub cx, di
    shr dx, cl
    mov word [eax+16B0H], dx
    lea edx, [edi+esi-10H]
    mov dword [eax+16B4H], edx
    jmp ?_0860
?_0859: mov dx, word [ebp+400H]
    shl dx, cl
    or word [eax+16B0H], dx
    add ecx, esi
    mov dword [eax+16B4H], ecx
?_0860: xor ecx, ecx
    pop edi
    mov cx, word [ebp+402H]
    pop esi
    pop ebp
    mov dword [eax+16ACH], ecx
    pop ebx
    add esp, 8
    ret
    nop
    nop
    nop
    nop
    nop
