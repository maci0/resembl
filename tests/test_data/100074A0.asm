; ---- 100074A0 ----
?_0744:
    sub esp, 8
    mov eax, dword [esp+10H]
    push ebx
    push ebp
    push esi
    mov esi, dword [esp+18H]
    push edi
    mov edi, dword [eax]
    mov eax, dword [eax+8H]
    or ebp, 0FFFFFFFFH
    mov ebx, dword [eax]
    mov ecx, dword [eax+0CH]
    xor eax, eax
    mov dword [esp+14H], ecx
    cmp ecx, eax
    mov dword [esp+10H], ebp
    mov dword [esi+1448H], eax
    mov dword [esi+144CH], 573
    jle ?_0748
    mov edx, edi
?_0745: cmp word [edx], 0
    jz ?_0746
    mov ecx, dword [esi+1448H]
    mov dword [esp+10H], eax
    inc ecx
    mov ebp, eax
    mov dword [esi+1448H], ecx
    mov dword [esi+ecx*4+0B54H], eax
    mov byte [eax+esi+1450H], 0
    jmp ?_0747
?_0746:
    mov word [edx+2H], 0
?_0747: mov ecx, dword [esp+14H]
    inc eax
    add edx, 4
    cmp eax, ecx
    jl ?_0745
?_0748: mov ecx, dword [esi+1448H]
    cmp ecx, 2
    jge ?_0753
?_0749: cmp ebp, 2
    jge ?_0750
    inc ebp
    mov eax, ebp
    jmp ?_0751
?_0750: xor eax, eax
?_0751: inc ecx
    mov dword [esi+1448H], ecx
    mov dword [esi+ecx*4+0B54H], eax
    mov word [edi+eax*4], 1
    mov byte [esi+eax+1450H], 0
    mov edx, dword [esi+16A0H]
    dec edx
    test ebx, ebx
    mov dword [esi+16A0H], edx
    jz ?_0752
    xor ecx, ecx
    mov cx, word [ebx+eax*4+2H]
    mov eax, dword [esi+16A4H]
    sub eax, ecx
    mov dword [esi+16A4H], eax
?_0752: mov ecx, dword [esi+1448H]
    cmp ecx, 2
    jl ?_0749
    mov dword [esp+10H], ebp
?_0753: mov edx, dword [esp+20H]
    mov dword [edx+4H], ebp
    mov eax, dword [esi+1448H]
    cdq
    sub eax, edx
    mov ebx, eax
    sar ebx, 1
    cmp ebx, 1
    jl ?_0755
?_0754: push ebx
    push edi
    push esi
    call ?_0759
    add esp, 12
    dec ebx
    cmp ebx, 1
    jge ?_0754
?_0755: mov eax, dword [esp+14H]
    mov dword [esp+14H], eax
    lea eax, [edi+eax*4]
    mov dword [esp+1CH], eax
?_0756: mov eax, dword [esi+1448H]
    mov ebx, dword [esi+0B58H]
    push 1
    push edi
    mov ecx, dword [esi+eax*4+0B54H]
    dec eax
    push esi
    mov dword [esi+0B58H], ecx
    mov dword [esi+1448H], eax
    call ?_0759
    mov edx, dword [esi+144CH]
    mov ebp, dword [esi+0B58H]
    add esp, 12
    dec edx
    mov eax, edx
    mov dword [esi+144CH], edx
    mov dword [esi+eax*4+0B54H], ebx
    mov ecx, dword [esi+144CH]
    dec ecx
    mov eax, ecx
    mov dword [esi+144CH], ecx
    mov dword [esi+eax*4+0B54H], ebp
    mov dx, word [edi+ebp*4]
    add dx, word [edi+ebx*4]
    mov eax, dword [esp+1CH]
    mov word [eax], dx
    mov al, byte [esi+ebx+1450H]
    mov cl, byte [esi+ebp+1450H]
    cmp al, cl
    jc ?_0757
    and eax, 0FFH
    jmp ?_0758
?_0757: and ecx, 0FFH
    mov eax, ecx
?_0758: mov ecx, dword [esp+14H]
    inc al
    push 1
    push edi
    mov byte [esi+ecx+1450H], al
    mov eax, dword [esp+24H]
    mov word [edi+ebp*4+2H], cx
    mov word [edi+ebx*4+2H], cx
    mov dword [esi+0B58H], ecx
    inc ecx
    add eax, 4
    push esi
    mov dword [esp+20H], ecx
    mov dword [esp+28H], eax
    call ?_0759
    mov eax, dword [esi+1448H]
    add esp, 12
    cmp eax, 2
    jge ?_0756
    mov edx, dword [esi+144CH]
    mov ecx, dword [esi+0B58H]
    dec edx
    mov dword [esi+144CH], edx
    mov eax, edx
    mov edx, dword [esp+20H]
    push edx
    push esi
    mov dword [esi+eax*4+0B54H], ecx
    call ?_0768
    mov eax, dword [esp+18H]
    add esi, 2868
    push esi
    push eax
    push edi
    call ?_0783
    add esp, 20
    pop edi
    pop esi
    pop ebp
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
    nop
    nop
