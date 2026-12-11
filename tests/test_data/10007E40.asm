; ---- 10007E40 ----
?_0815:
    sub esp, 8
    mov eax, dword [esp+10H]
    push ebx
    xor ebx, ebx
    xor edx, edx
    mov bx, word [eax+2H]
    push esi
    test ebx, ebx
    push edi
    mov dword [esp+0CH], -1
    mov ecx, 7
    mov esi, 4
    jnz ?_0816
    mov ecx, 138
    mov esi, 3
?_0816: mov edi, dword [esp+20H]
    test edi, edi
    jl ?_0842
    add eax, 6
    inc edi
    mov dword [esp+20H], eax
    mov eax, dword [esp+18H]
    push ebp
    mov dword [esp+14H], edi
?_0817: mov edi, dword [esp+24H]
    mov ebp, ebx
    xor ebx, ebx
    inc edx
    mov bx, word [edi]
    cmp edx, ecx
    mov dword [esp+1CH], ebx
    mov dword [esp+20H], edx
    jge ?_0818
    cmp ebp, ebx
    je ?_0841
?_0818: cmp edx, esi
    jge ?_0822
?_0819: mov ecx, dword [eax+16B4H]
    xor esi, esi
    mov si, word [eax+ebp*4+0A76H]
    mov edi, 16
    sub edi, esi
    cmp ecx, edi
    jle ?_0820
    xor edx, edx
    mov dx, word [eax+ebp*4+0A74H]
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
    mov edx, dword [esp+20H]
    jmp ?_0821
?_0820: mov di, word [eax+ebp*4+0A74H]
    shl di, cl
    or word [eax+16B0H], di
    add ecx, esi
    mov dword [eax+16B4H], ecx
?_0821: dec edx
    mov dword [esp+20H], edx
    jne ?_0819
    jmp ?_0838
?_0822: test ebp, ebp
    je ?_0829
    cmp ebp, dword [esp+10H]
    je ?_0825
    mov ecx, dword [eax+16B4H]
    xor esi, esi
    mov si, word [eax+ebp*4+0A76H]
    mov edi, 16
    sub edi, esi
    cmp ecx, edi
    jle ?_0823
    xor edx, edx
    mov dx, word [eax+ebp*4+0A74H]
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
    mov edx, dword [esp+20H]
    jmp ?_0824
?_0823: mov di, word [eax+ebp*4+0A74H]
    shl di, cl
    or word [eax+16B0H], di
    add ecx, esi
    mov dword [eax+16B4H], ecx
?_0824: dec edx
    mov dword [esp+20H], edx
?_0825: mov ecx, dword [eax+16B4H]
    xor esi, esi
    mov si, word [eax+0AB6H]
    mov edi, 16
    sub edi, esi
    cmp ecx, edi
    jle ?_0826
    xor edx, edx
    mov dx, word [eax+0AB4H]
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
    mov edx, dword [esp+20H]
    jmp ?_0827
?_0826: mov di, word [eax+0AB4H]
    shl di, cl
    or word [eax+16B0H], di
    add ecx, esi
    mov dword [eax+16B4H], ecx
?_0827: mov ecx, dword [eax+16B4H]
    cmp ecx, 14
    jle ?_0828
    add edx, -3
    mov esi, edx
    shl esi, cl
    mov ecx, dword [eax+8H]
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
    mov byte [esi+edi], cl
    mov ecx, dword [eax+14H]
    mov esi, dword [eax+16B4H]
    inc ecx
    mov dword [eax+14H], ecx
    mov cx, 16
    sub cx, si
    shr dx, cl
    add esi, -14
    mov dword [eax+16B4H], esi
    mov word [eax+16B0H], dx
    jmp ?_0838
?_0828: add edx, -3
    shl edx, cl
    or word [eax+16B0H], dx
    add ecx, 2
    jmp ?_0837
?_0829: cmp edx, 10
    jg ?_0833
    mov ecx, dword [eax+16B4H]
    xor esi, esi
    mov si, word [eax+0ABAH]
    mov edi, 16
    sub edi, esi
    cmp ecx, edi
    jle ?_0830
    xor edx, edx
    mov dx, word [eax+0AB8H]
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
    mov edx, dword [esp+20H]
    jmp ?_0831
?_0830: mov di, word [eax+0AB8H]
    shl di, cl
    or word [eax+16B0H], di
    add ecx, esi
    mov dword [eax+16B4H], ecx
?_0831: mov ecx, dword [eax+16B4H]
    cmp ecx, 13
    jle ?_0832
    add edx, -3
    mov esi, edx
    shl esi, cl
    mov ecx, dword [eax+8H]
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
    mov byte [esi+edi], cl
    mov ecx, dword [eax+14H]
    mov esi, dword [eax+16B4H]
    inc ecx
    mov dword [eax+14H], ecx
    mov cx, 16
    sub cx, si
    shr dx, cl
    add esi, -13
    mov dword [eax+16B4H], esi
    mov word [eax+16B0H], dx
    jmp ?_0838
?_0832: add edx, -3
    shl edx, cl
    or word [eax+16B0H], dx
    add ecx, 3
    jmp ?_0837
?_0833: mov ecx, dword [eax+16B4H]
    xor esi, esi
    mov si, word [eax+0ABEH]
    mov edi, 16
    sub edi, esi
    cmp ecx, edi
    jle ?_0834
    xor edx, edx
    mov dx, word [eax+0ABCH]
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
    mov edx, dword [esp+20H]
    jmp ?_0835
?_0834: mov di, word [eax+0ABCH]
    shl di, cl
    or word [eax+16B0H], di
    add ecx, esi
    mov dword [eax+16B4H], ecx
?_0835: mov ecx, dword [eax+16B4H]
    cmp ecx, 9
    jle ?_0836
    add edx, -11
    mov esi, edx
    shl esi, cl
    mov ecx, dword [eax+8H]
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
    mov byte [esi+edi], cl
    mov ecx, dword [eax+14H]
    mov esi, dword [eax+16B4H]
    inc ecx
    mov dword [eax+14H], ecx
    mov cx, 16
    sub cx, si
    shr dx, cl
    add esi, -9
    mov dword [eax+16B4H], esi
    mov word [eax+16B0H], dx
    jmp ?_0838
?_0836: add edx, -11
    shl edx, cl
    or word [eax+16B0H], dx
    add ecx, 7
?_0837: mov dword [eax+16B4H], ecx
?_0838: mov ebx, dword [esp+1CH]
    xor edx, edx
    test ebx, ebx
    mov dword [esp+10H], ebp
    jnz ?_0839
    mov ecx, 138
    mov esi, 3
    jmp ?_0841
?_0839: cmp ebp, ebx
    jnz ?_0840
    mov ecx, 6
    mov esi, 3
    jmp ?_0841
?_0840: mov ecx, 7
    mov esi, 4
?_0841: mov ebp, dword [esp+24H]
    mov edi, dword [esp+14H]
    add ebp, 4
    dec edi
    mov dword [esp+24H], ebp
    mov dword [esp+14H], edi
    jne ?_0817
    pop ebp
?_0842: pop edi
    pop esi
    pop ebx
    add esp, 8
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
