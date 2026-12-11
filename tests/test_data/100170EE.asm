; ---- 100170EE ----
?_2610:
    mov eax, 32767
    mov cl, -1
    mov word [?_5384], ax
    mov word [?_5385], ax
    mov eax, dword [esp+4H]
    mov byte [?_5382], cl
    cmp eax, edx
    mov dword [?_5383], -1
    mov dword [?_5535], edx
    mov byte [?_5386], cl
    mov byte [?_5537], 1
    mov dword [?_5538], edx
    mov byte [?_5536], dl
    jle ?_2620
    push ebp
    push esi
    push edi
    lea edx, [esp+10H]
    mov ebp, eax
?_2611: add edx, 4
    xor eax, eax
    mov al, byte [edx]
    cmp eax, 6
    ja ?_2619
    jmp near [?_2621+eax*4]
?_2612: mov al, byte [edx+4H]
    add edx, 4
    mov byte [?_5382], al
    jmp ?_2619
?_2613: mov ecx, dword [edx+4H]
    add edx, 4
    mov dword [?_5383], ecx
    jmp ?_2619
?_2614: mov edi, dword [edx+4H]
    add edx, 4
    or ecx, 0FFFFFFFFH
    xor eax, eax
    repne scasb
    not ecx
    sub edi, ecx
    mov eax, ecx
    mov esi, edi
    mov edi, dword [?_5535]
    shr ecx, 2
    rep movsd
    mov ecx, eax
    and ecx, 03H
    rep movsb
    jmp ?_2619
?_2615: mov cx, word [edx+4H]
    add edx, 4
    mov word [?_5384], cx
    jmp ?_2619
?_2616: mov ax, word [edx+4H]
    add edx, 4
    mov word [?_5385], ax
    jmp ?_2619
?_2617: mov cl, byte [edx+4H]
    add edx, 4
    mov byte [?_5386], cl
    jmp ?_2619
?_2618: mov byte [?_5536], 1
?_2619: dec ebp
    jne ?_2611
    pop edi
    pop esi
    pop ebp
?_2620: mov edx, dword [?_5690]
    mov dword [?_5545], edx
    jmp ?_2587
    nop
?_2621:
    dd ?_2612
    dd ?_2613
    dd ?_2614
    dd ?_2615
    dd ?_2616
    dd ?_2617
    dd ?_2618
ALIGN 16
?_2622: mov eax, dword [?_5690]
    lea ecx, [eax+0A900H]
    cmp eax, ecx
    jnc ?_2625
?_2623: cmp byte [eax], 0
    jz ?_2624
    add eax, 169
    cmp eax, ecx
    jc ?_2623
    xor eax, eax
    ret
?_2624: cmp eax, ecx
    jc ?_2626
?_2625: xor eax, eax
?_2626: ret
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
